"""
Extract NBA game schedule and team form metrics from nba_api.

Outputs:
  - data/raw/games_{date}.csv — today's scheduled games
  - data/raw/form_{date}.csv — last-5-game form metrics for teams playing today
"""
import os
import sys
import logging
import time

import pandas as pd
import pytz
from datetime import datetime
from nba_api.stats.endpoints import scoreboardv2, teamgamelog

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

HEADERS = {
    "Host": "stats.nba.com",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.5",
    "Referer": "https://www.nba.com/",
}


def get_current_season() -> str:
    """Derive the NBA season string (e.g. '2025-26') from today's date."""
    est = pytz.timezone("US/Eastern")
    now = datetime.now(est)
    if now.month > 8:
        return f"{now.year}-{str(now.year + 1)[2:]}"
    return f"{now.year - 1}-{str(now.year)[2:]}"


def fetch_games(target_date: datetime) -> pd.DataFrame | None:
    """Fetch today's NBA scoreboard."""
    date_str = target_date.strftime("%Y-%m-%d")
    log.info("Fetching games for %s", date_str)

    board = scoreboardv2.ScoreboardV2(
        game_date=date_str, headers=HEADERS, timeout=60
    )
    games_df = board.get_data_frames()[0]

    if games_df.empty:
        log.warning("No games found for %s", date_str)
        return None

    cols = ["GAME_DATE_EST", "GAME_ID", "GAME_STATUS_TEXT", "HOME_TEAM_ID", "VISITOR_TEAM_ID"]
    games_clean = games_df[cols].copy()

    # Map team IDs to abbreviations from the linescore
    linescore = board.get_data_frames()[1]
    team_map = dict(zip(linescore["TEAM_ID"], linescore["TEAM_ABBREVIATION"]))
    games_clean["HOME_TEAM"] = games_clean["HOME_TEAM_ID"].map(team_map)
    games_clean["AWAY_TEAM"] = games_clean["VISITOR_TEAM_ID"].map(team_map)

    return games_clean


def fetch_team_form(team_id: int, season: str, n_games: int = 5) -> dict | None:
    """Fetch rolling form metrics for a single team."""
    try:
        game_log = teamgamelog.TeamGameLog(
            team_id=team_id, season=season, headers=HEADERS, timeout=60
        )
        df = game_log.get_data_frames()[0]
        recent = df.head(n_games)

        if recent.empty:
            return None

        wins = recent["WL"].value_counts().get("W", 0)
        losses = recent["WL"].value_counts().get("L", 0)
        avg_pts = recent["PTS"].mean()
        avg_pts_against = (recent["PTS"] - recent["PLUS_MINUS"]).mean()

        return {
            "team_id": team_id,
            f"last_{n_games}_w": wins,
            f"last_{n_games}_l": losses,
            f"last_{n_games}_pts_for": round(avg_pts, 1),
            f"last_{n_games}_pts_against": round(avg_pts_against, 1),
            f"last_{n_games}_net_rtg": round(recent["PLUS_MINUS"].mean(), 1),
        }
    except Exception as e:
        log.error("Error fetching form for team %s: %s", team_id, e)
        return None


def main():
    est = pytz.timezone("US/Eastern")
    today = datetime.now(est)
    date_str = today.strftime("%Y-%m-%d")
    os.makedirs(RAW_DIR, exist_ok=True)

    # 1. Games
    games_df = fetch_games(today)
    if games_df is not None and not games_df.empty:
        path = os.path.join(RAW_DIR, f"games_{date_str}.csv")
        games_df.to_csv(path, index=False)
        log.info("Saved %d games to %s", len(games_df), path)

        # 2. Team form
        teams = set(
            games_df["HOME_TEAM_ID"].tolist() + games_df["VISITOR_TEAM_ID"].tolist()
        )
        season = get_current_season()
        log.info("Fetching form for %d teams (season %s)", len(teams), season)

        form_data = []
        for tid in teams:
            form = fetch_team_form(tid, season)
            if form:
                form_data.append(form)
            time.sleep(0.6)  # nba_api rate limit

        if form_data:
            form_df = pd.DataFrame(form_data)
            form_df["date"] = date_str
            form_path = os.path.join(RAW_DIR, f"form_{date_str}.csv")
            form_df.to_csv(form_path, index=False)
            log.info("Saved form data to %s", form_path)
    else:
        log.warning("No games today — skipping form fetch")


if __name__ == "__main__":
    main()
