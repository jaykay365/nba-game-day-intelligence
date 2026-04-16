"""
Extract NBA injury reports from CBS Sports via web scraping.

Parses the CBS Sports injury page for all NBA teams, extracting player name,
position, injury status, and last update date.

Outputs: data/raw/injuries_{date}.csv
"""
import os
import sys
import logging

import requests
from bs4 import BeautifulSoup
import pandas as pd
import pytz
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import CBS_INJURIES_URL, RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}


def scrape_injuries() -> pd.DataFrame | None:
    """Scrape the CBS Sports NBA injury page."""
    log.info("Scraping injuries from CBS Sports...")

    response = requests.get(CBS_INJURIES_URL, headers=HEADERS, timeout=30)
    if response.status_code != 200:
        log.error("CBS Sports returned status %d", response.status_code)
        return None

    soup = BeautifulSoup(response.content, "html.parser")
    team_divs = soup.find_all("div", class_="TableBaseWrapper")

    injuries = []
    for div in team_divs:
        team_tag = div.find("span", class_="TeamName")
        if not team_tag:
            continue
        team_name = team_tag.get_text(strip=True)

        tbody = div.find("tbody")
        if not tbody:
            continue

        for row in tbody.find_all("tr"):
            cols = row.find_all("td")
            if len(cols) >= 4:
                injuries.append({
                    "Team": team_name,
                    "Player": cols[0].get_text(strip=True),
                    "Position": cols[1].get_text(strip=True),
                    "Updated": cols[2].get_text(strip=True),
                    "Status": cols[3].get_text(strip=True),
                })

    log.info("Found %d injury records across %d teams", len(injuries), len(team_divs))
    return pd.DataFrame(injuries) if injuries else None


def main():
    est = pytz.timezone("US/Eastern")
    date_str = datetime.now(est).strftime("%Y-%m-%d")
    os.makedirs(RAW_DIR, exist_ok=True)

    df = scrape_injuries()
    if df is not None and not df.empty:
        df["scrape_date"] = date_str
        path = os.path.join(RAW_DIR, f"injuries_{date_str}.csv")
        df.to_csv(path, index=False)
        log.info("Saved %d injuries to %s", len(df), path)
    else:
        log.warning("No injuries found or scraping failed")


if __name__ == "__main__":
    main()
