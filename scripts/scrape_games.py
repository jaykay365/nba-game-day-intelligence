"""
Extract NBA game schedule and team form metrics from ESPN APIs.

No API key required. ESPN is fast and reliable.

Outputs:
  - data/raw/games_{date}.csv  — today's scheduled games
  - data/raw/form_{date}.csv   — last-5-game form metrics for teams playing today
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
    """Fetch today's NBA games from ESPN's scoreboard API."""
    date_str = target_date.strftime("%Y-%m-%d")
    espn_date = target_date.strftime("%Y%m%d")
    log.info("Fetching games for %s from ESPN...", date_str)

    try:
        data = espn_request(ESPN_SCOREBOARD, params={"dates": espn_date})
    except Exception as e:
        log.error("ESPN scoreboard request failed: %s", e)
        return None

    events = data.get("events", [])
    if not events:
        log.warning("No games found for %s", date_str)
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

        rows.append({
            "GAME_DATE_EST": date_str,
            "GAME_ID": event.get("id", ""),
            "GAME_STATUS_TEXT": event["status"]["type"].get("shortDetail", "TBD"),
            "HOME_TEAM_ID": TEAM_ABBR_TO_ID.get(home_abbr, 0),
            "VISITOR_TEAM_ID": TEAM_ABBR_TO_ID.get(away_abbr, 0),
            "HOME_TEAM": home_abbr,
            "AWAY_TEAM": away_abbr,
        })

    log.info("Found %d games", len(rows))
    return pd.DataFrame(rows)


def fetch_all_form(n_games: int = 5, lookback_days: int = 14) -> pd.DataFrame:
    """
    Build last-N-game form for all teams by scanning recent ESPN scoreboards.
    Looks back up to lookback_days to collect enough completed games per team.
    """
    log.info("Building team form from last %d days of ESPN results...", lookback_days)
    team_games: dict[str, list] = {}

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
                # Only keep the last n_games results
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
        })

    log.info("Built form data for %d teams", len(rows))
    return pd.DataFrame(rows)


def main():
    est = pytz.timezone("US/Eastern")
    today = datetime.now(est)
    date_str = today.strftime("%Y-%m-%d")
    os.makedirs(RAW_DIR, exist_ok=True)

    # 1. Today's games
    games_df = fetch_games(today)
    if games_df is None or games_df.empty:
        log.error("No games data — exiting")
        raise SystemExit(1)

    path = os.path.join(RAW_DIR, f"games_{date_str}.csv")
    games_df.to_csv(path, index=False)
    log.info("Saved %d games to %s", len(games_df), path)

    # 2. Form data for all teams in today's slate
    playing_teams = set(games_df["HOME_TEAM"].tolist() + games_df["AWAY_TEAM"].tolist())
    form_df = fetch_all_form(n_games=5, lookback_days=14)

    if not form_df.empty:
        form_df["date"] = date_str
        form_path = os.path.join(RAW_DIR, f"form_{date_str}.csv")
        form_df.to_csv(form_path, index=False)
        log.info("Saved form data to %s", form_path)
    else:
        log.warning("No form data collected")


if __name__ == "__main__":
    main()
