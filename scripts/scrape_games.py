"""
Pull today's NBA games and last-5 form stats from ESPN.

Writes:
  data/raw/games_{date}.csv  - today's scheduled games
  data/raw/form_{date}.csv   - last-5 form per team (W-L, PPG, net rating)
"""
import os
import sys
import logging
from datetime import datetime, timedelta

import requests
import pandas as pd
import pytz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import RAW_DIR, TEAM_ABBR_TO_ID

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# ESPN uses shortened abbreviations for a few teams
ESPN_ABBR_FIX = {"GS": "GSW", "NY": "NYK", "NO": "NOP", "SA": "SAS"}


def espn_request(url, params=None):
    resp = requests.get(url, params=params, timeout=15, headers=HEADERS)
    resp.raise_for_status()
    return resp.json()


def fetch_games(target_date: datetime) -> pd.DataFrame | None:
    """Fetch the scoreboard for a given day."""
    date_str = target_date.strftime("%Y-%m-%d")
    espn_date = target_date.strftime("%Y%m%d")
    log.info("fetching games for %s", date_str)

    try:
        data = espn_request(ESPN_SCOREBOARD, params={"dates": espn_date})
    except Exception as e:
        log.error("ESPN request failed: %s", e)
        return None

    events = data.get("events", [])
    if not events:
        log.warning("no games found for %s", date_str)
        return None

    rows = []
    for event in events:
        comp = event["competitions"][0]
        competitors = comp["competitors"]
        try:
            home = next(t for t in competitors if t["homeAway"] == "home")
            away = next(t for t in competitors if t["homeAway"] == "away")
        except StopIteration:
            continue

        home_abbr = ESPN_ABBR_FIX.get(home["team"]["abbreviation"], home["team"]["abbreviation"])
        away_abbr = ESPN_ABBR_FIX.get(away["team"]["abbreviation"], away["team"]["abbreviation"])

        # playoff metadata: season.type 3 = post-season; series summary like
        # "NY leads series 3-1"; notes like "NBA Finals - Game 4"
        season_type = (event.get("season") or {}).get("type", "")
        notes = comp.get("notes") or []
        game_note = notes[0].get("headline", "") if notes else ""
        series_summary = (comp.get("series") or {}).get("summary", "")

        # New columns are appended at the end so the positional CSV mapping
        # in the Glue raw_games table stays valid for older files.
        rows.append({
            "GAME_DATE_EST": date_str,
            "GAME_ID": event.get("id", ""),
            "GAME_STATUS_TEXT": event["status"]["type"].get("shortDetail", "TBD"),
            "HOME_TEAM_ID": TEAM_ABBR_TO_ID.get(home_abbr, 0),
            "VISITOR_TEAM_ID": TEAM_ABBR_TO_ID.get(away_abbr, 0),
            "HOME_TEAM": home_abbr,
            "AWAY_TEAM": away_abbr,
            "SEASON_TYPE": season_type,
            "GAME_NOTE": game_note,
            "SERIES_SUMMARY": series_summary,
            "HOME_SCORE": home.get("score", ""),
            "AWAY_SCORE": away.get("score", ""),
        })

    log.info("found %d games", len(rows))
    return pd.DataFrame(rows)


def fetch_all_form(n_games: int = 5, lookback_days: int = 14) -> pd.DataFrame:
    """
    Walk back through recent ESPN scoreboards and build a last-N record
    for each team. We scan up to lookback_days so we can pick up enough
    completed games per team.
    """
    log.info("building team form (last %d days)", lookback_days)
    team_games: dict[str, list] = {}
    last_played: dict[str, int] = {}  # days_ago of each team's most recent game

    for days_ago in range(1, lookback_days + 1):
        d = (datetime.now() - timedelta(days=days_ago)).strftime("%Y%m%d")
        try:
            data = espn_request(ESPN_SCOREBOARD, params={"dates": d})
        except Exception:
            continue

        for event in data.get("events", []):
            comp = event["competitions"][0]
            if not comp.get("status", {}).get("type", {}).get("completed", False):
                continue

            for team in comp["competitors"]:
                abbr = ESPN_ABBR_FIX.get(team["team"]["abbreviation"], team["team"]["abbreviation"])
                opp = next(t for t in comp["competitors"] if t != team)
                try:
                    pts = int(team.get("score") or 0)
                    opp_pts = int(opp.get("score") or 0)
                except (ValueError, TypeError):
                    continue

                if abbr not in team_games:
                    team_games[abbr] = []
                    # first sighting walking backwards = most recent game
                    last_played[abbr] = days_ago
                # cap at n_games per team
                if len(team_games[abbr]) < n_games:
                    team_games[abbr].append({
                        "pts": pts,
                        "opp_pts": opp_pts,
                        "win": team.get("winner", False),
                    })

    rows = []
    for abbr, games in team_games.items():
        if not games:
            continue
        team_id = TEAM_ABBR_TO_ID.get(abbr, 0)
        wins = sum(1 for g in games if g["win"])
        losses = len(games) - wins
        avg_pts = sum(g["pts"] for g in games) / len(games)
        avg_opp = sum(g["opp_pts"] for g in games) / len(games)
        rows.append({
            "team_id": team_id,
            f"last_{n_games}_w": wins,
            f"last_{n_games}_l": losses,
            f"last_{n_games}_pts_for": round(avg_pts, 1),
            f"last_{n_games}_pts_against": round(avg_opp, 1),
            f"last_{n_games}_net_rtg": round(avg_pts - avg_opp, 1),
            # 0 = played yesterday (back-to-back tonight), 1 = one day off, ...
            "rest_days": last_played[abbr] - 1,
        })

    log.info("built form for %d teams", len(rows))
    return pd.DataFrame(rows)


def main():
    est = pytz.timezone("US/Eastern")
    today = datetime.now(est)
    date_str = today.strftime("%Y-%m-%d")
    os.makedirs(RAW_DIR, exist_ok=True)

    # today's slate. An empty slate (off days, deep offseason) is a normal
    # condition, not a failure — exit 0 so the CI cron doesn't go red.
    games_df = fetch_games(today)
    if games_df is None or games_df.empty:
        log.info("no games scheduled for %s; nothing to write", date_str)
    else:
        path = os.path.join(RAW_DIR, f"games_{date_str}.csv")
        games_df.to_csv(path, index=False)
        log.info("saved %d games to %s", len(games_df), path)

    # form for everyone (we don't filter to playing teams since the dbt
    # model joins by id and the extra teams are cheap)
    form_df = fetch_all_form(n_games=5, lookback_days=14)
    if not form_df.empty:
        form_df["date"] = date_str
        # explicit order: rest_days must stay after date so the positional
        # Glue mapping for raw_form keeps working on older files
        cols = ["team_id", "last_5_w", "last_5_l", "last_5_pts_for",
                "last_5_pts_against", "last_5_net_rtg", "date", "rest_days"]
        form_df = form_df[cols]
        form_path = os.path.join(RAW_DIR, f"form_{date_str}.csv")
        form_df.to_csv(form_path, index=False)
        log.info("saved form to %s", form_path)
    else:
        log.warning("no form data collected")


if __name__ == "__main__":
    main()
