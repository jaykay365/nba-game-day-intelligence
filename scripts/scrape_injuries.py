"""
Pull current NBA injuries from ESPN's league-wide endpoint.

One API call returns all 30 teams. No key required.
Writes data/raw/injuries_{date}.csv.
"""
import os
import sys
import logging

import requests
import pandas as pd
import pytz
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import RAW_DIR, TEAM_NAME_TO_ABBR, TEAM_ALIAS_TO_ABBR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

ESPN_INJURIES_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
HEADERS = {"User-Agent": "Mozilla/5.0"}


def fetch_injuries() -> pd.DataFrame | None:
    """Hit the ESPN injuries endpoint and flatten it into rows."""
    log.info("fetching NBA injuries from ESPN")
    try:
        resp = requests.get(ESPN_INJURIES_URL, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        log.error("ESPN request failed: %s", e)
        return None

    team_blocks = data.get("injuries", [])
    log.info("got injury data for %d teams", len(team_blocks))

    rows = []
    for team_block in team_blocks:
        team_display = team_block.get("displayName", "")
        # ESPN gives full names; convert to 3-letter codes
        abbr = TEAM_NAME_TO_ABBR.get(team_display) or TEAM_ALIAS_TO_ABBR.get(team_display)
        if not abbr:
            log.debug("could not map team name '%s', skipping", team_display)
            continue

        for inj in team_block.get("injuries", []):
            athlete  = inj.get("athlete", {})
            position = (athlete.get("position") or {}).get("abbreviation", "")
            details  = (inj.get("details")  or {}).get("detail", "")
            rows.append({
                "team_abbr": abbr,
                "Player":    athlete.get("displayName", "Unknown"),
                "Position":  position,
                "Status":    inj.get("status", "Unknown"),
                "Injury":    details or inj.get("shortComment", ""),
                "Updated":   inj.get("date", ""),
            })

    if not rows:
        log.warning("no injury records in ESPN response")
        return None

    df = pd.DataFrame(rows)
    log.info("collected %d injuries across %d teams", len(df), df["team_abbr"].nunique())
    return df


def main():
    est      = pytz.timezone("US/Eastern")
    date_str = datetime.now(est).strftime("%Y-%m-%d")
    os.makedirs(RAW_DIR, exist_ok=True)

    df = fetch_injuries()
    if df is not None and not df.empty:
        df["scrape_date"] = date_str
        path = os.path.join(RAW_DIR, f"injuries_{date_str}.csv")
        df.to_csv(path, index=False)
        log.info("saved %d records to %s", len(df), path)
    else:
        # not fatal; dashboard just shows "all clear" when no injury file exists
        log.warning("no injury data saved")


if __name__ == "__main__":
    main()
