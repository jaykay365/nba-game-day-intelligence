"""
Extract NBA injury reports from ESPN's league-wide injuries endpoint.

Single API call returns all 30 teams. No key required, same infrastructure
as the games and form scrapers.

Outputs: data/raw/injuries_{date}.csv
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
    """
    Fetch all NBA injuries from ESPN in a single request.

    Response structure:
      data['injuries'] → list of team objects
        team['displayName']  → 'Atlanta Hawks'
        team['injuries']     → list of player injury objects
          inj['athlete']['displayName']            → player name
          inj['athlete']['position']['abbreviation'] → position
          inj['status']                            → 'Out' / 'Questionable' etc.
          inj['details']['detail']                 → injury description
          inj['date']                              → ISO timestamp
    """
    log.info("Fetching NBA injuries from ESPN...")
    try:
        resp = requests.get(ESPN_INJURIES_URL, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        log.error("ESPN injuries request failed: %s", e)
        return None

    team_blocks = data.get("injuries", [])
    log.info("ESPN returned injury data for %d teams", len(team_blocks))

    rows = []
    for team_block in team_blocks:
        team_display = team_block.get("displayName", "")
        # Map full team name → 3-letter abbreviation using config lookups
        abbr = (
            TEAM_NAME_TO_ABBR.get(team_display)
            or TEAM_ALIAS_TO_ABBR.get(team_display)
        )
        if not abbr:
            log.debug("Could not map team name '%s' — skipping", team_display)
            continue

        for inj in team_block.get("injuries", []):
            athlete = inj.get("athlete", {})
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
        log.warning("No injury records parsed from ESPN response")
        return None

    df = pd.DataFrame(rows)
    log.info("Collected %d injury records across %d teams", len(df), df["Team"].nunique())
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
        log.info("Saved %d injury records to %s", len(df), path)
    else:
        # Non-fatal — dashboard shows 'All Clear' when no injury file exists
        log.warning("No injury data saved — dashboard will show All Clear for all games")


if __name__ == "__main__":
    main()
