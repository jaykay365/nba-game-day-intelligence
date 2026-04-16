"""
Extract NBA betting odds from The Odds API.

Pulls moneyline, spreads, and totals. Prefers DraftKings as the bookmaker
source, falling back to the first available bookmaker.

Outputs: data/raw/odds_{date}.csv
"""
import os
import sys
import logging

import requests
import pandas as pd
import pytz
from datetime import datetime
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import ODDS_API_KEY, ODDS_API_BASE, RAW_DIR

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

SPORT = "basketball_nba"


def fetch_odds(api_key: str) -> pd.DataFrame | None:
    """Fetch current NBA odds from The Odds API."""
    log.info("Fetching NBA odds...")

    url = (
        f"{ODDS_API_BASE}/{SPORT}/odds/"
        f"?apiKey={api_key}&regions=us&markets=h2h,spreads,totals"
        f"&oddsFormat=american&dateFormat=iso"
    )
    response = requests.get(url, timeout=30)

    if response.status_code != 200:
        log.error("Odds API returned %d: %s", response.status_code, response.text)
        return None

    remaining = response.headers.get("x-requests-remaining", "?")
    log.info("API requests remaining: %s", remaining)

    data = response.json()
    odds_list = []

    for game in data:
        if not game["bookmakers"]:
            continue

        # Prefer DraftKings
        bookmaker = next(
            (bm for bm in game["bookmakers"] if bm["key"] == "draftkings"),
            game["bookmakers"][0],
        )

        row = {
            "game_id_txt": game["id"],
            "commence_time": game["commence_time"],
            "home_team": game["home_team"],
            "away_team": game["away_team"],
            "bookmaker": bookmaker["title"],
            "ml_home": None, "ml_away": None,
            "spread_home": None, "spread_away": None,
            "total_over": None, "total_under": None,
        }

        for market in bookmaker["markets"]:
            for outcome in market["outcomes"]:
                if market["key"] == "h2h":
                    if outcome["name"] == game["home_team"]:
                        row["ml_home"] = outcome["price"]
                    elif outcome["name"] == game["away_team"]:
                        row["ml_away"] = outcome["price"]
                elif market["key"] == "spreads":
                    if outcome["name"] == game["home_team"]:
                        row["spread_home"] = outcome.get("point")
                    elif outcome["name"] == game["away_team"]:
                        row["spread_away"] = outcome.get("point")
                elif market["key"] == "totals":
                    if outcome["name"] == "Over":
                        row["total_over"] = outcome.get("point")
                    elif outcome["name"] == "Under":
                        row["total_under"] = outcome.get("point")

        odds_list.append(row)

    return pd.DataFrame(odds_list) if odds_list else None


def main():
    api_key = ODDS_API_KEY or os.environ.get("ODDS_API_KEY")
    if not api_key:
        log.error("ODDS_API_KEY not set. Add it to .env or environment variables.")
        return

    est = pytz.timezone("US/Eastern")
    date_str = datetime.now(est).strftime("%Y-%m-%d")
    os.makedirs(RAW_DIR, exist_ok=True)

    df = fetch_odds(api_key)

    if df is not None and not df.empty:
        df["scrape_timestamp"] = datetime.now(est).isoformat()
        path = os.path.join(RAW_DIR, f"odds_{date_str}.csv")
        df.to_csv(path, index=False)
        log.info("Saved %d game odds to %s", len(df), path)
    else:
        log.warning("No odds available or fetch failed")


if __name__ == "__main__":
    main()
