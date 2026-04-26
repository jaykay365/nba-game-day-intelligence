"""
Extract NBA injury reports from the ESPN API.

Uses ESPN's public team-injuries endpoint — the same infrastructure
as our games/form scraper, so no web scraping or API key required.

Falls back to CBS Sports HTML scraping if ESPN returns no data.

Outputs: data/raw/injuries_{date}.csv
"""
import os
import sys
import logging
import time

import requests
import pandas as pd
import pytz
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import RAW_DIR, CBS_INJURIES_URL

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

ESPN_TEAMS_URL  = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# ESPN uses shortened abbreviations for a few teams (same map as scrape_games.py)
ESPN_ABBR_FIX = {"GS": "GSW", "NY": "NYK", "NO": "NOP", "SA": "SAS"}


def espn_request(url: str, params: dict | None = None) -> dict:
    resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# ESPN source (primary)
# ---------------------------------------------------------------------------
def fetch_espn_team_ids() -> dict[str, str]:
    """Return {espn_team_id: abbr} for all 30 NBA teams."""
    data   = espn_request(ESPN_TEAMS_URL, params={"limit": 40})
    teams  = (
        data.get("sports", [{}])[0]
            .get("leagues", [{}])[0]
            .get("teams", [])
    )
    result = {}
    for entry in teams:
        t    = entry.get("team", {})
        tid  = t.get("id")
        abbr = ESPN_ABBR_FIX.get(t.get("abbreviation", ""), t.get("abbreviation", ""))
        if tid and abbr:
            result[str(tid)] = abbr
    log.info("Fetched %d ESPN team IDs", len(result))
    return result


def fetch_espn_injuries() -> pd.DataFrame | None:
    """Fetch injury data for all teams via ESPN's per-team injuries endpoint."""
    try:
        team_map = fetch_espn_team_ids()
    except Exception as e:
        log.error("Could not fetch ESPN team list: %s", e)
        return None

    rows = []
    for espn_id, abbr in team_map.items():
        url = f"{ESPN_TEAMS_URL}/{espn_id}/injuries"
        try:
            data = espn_request(url)
        except Exception as e:
            log.debug("No injury data for %s (%s): %s", abbr, espn_id, e)
            time.sleep(0.1)
            continue

        # ESPN returns injuries under "items" or "injuries" depending on version
        items = data.get("items") or data.get("injuries") or []
        for inj in items:
            athlete = inj.get("athlete", {})
            # Status can be under "status", "type", or a nested object
            status_raw = (
                inj.get("status")
                or (inj.get("type") or {}).get("text")
                or "Unknown"
            )
            rows.append({
                "Team":     abbr,
                "Player":   athlete.get("displayName", "Unknown"),
                "Position": (athlete.get("position") or {}).get("abbreviation", ""),
                "Status":   status_raw,
                "Injury":   (inj.get("details") or {}).get("detail", inj.get("longComment", "")),
                "Updated":  inj.get("date", ""),
                "Source":   "ESPN",
            })

        time.sleep(0.05)   # be polite — 30 teams × 50 ms = ~1.5 s total

    if rows:
        log.info("ESPN injuries: %d records across teams", len(rows))
        return pd.DataFrame(rows)

    log.warning("ESPN returned no injury records")
    return None


# ---------------------------------------------------------------------------
# CBS Sports fallback (secondary)
# ---------------------------------------------------------------------------
def fetch_cbs_injuries() -> pd.DataFrame | None:
    """Scrape CBS Sports injury page as a fallback."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        log.warning("beautifulsoup4 not installed — skipping CBS fallback")
        return None

    log.info("Falling back to CBS Sports scraping...")
    try:
        resp = requests.get(CBS_INJURIES_URL, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            log.error("CBS Sports returned HTTP %d", resp.status_code)
            return None
    except Exception as e:
        log.error("CBS Sports request failed: %s", e)
        return None

    soup = resp.content
    team_divs = __import__("bs4").BeautifulSoup(soup, "html.parser").find_all(
        "div", class_="TableBaseWrapper"
    )

    rows = []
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
                rows.append({
                    "Team":    team_name,
                    "Player":  cols[0].get_text(strip=True),
                    "Position":cols[1].get_text(strip=True),
                    "Updated": cols[2].get_text(strip=True),
                    "Status":  cols[3].get_text(strip=True),
                    "Source":  "CBS",
                })

    if rows:
        log.info("CBS Sports injuries: %d records", len(rows))
        return pd.DataFrame(rows)

    log.warning("CBS Sports returned no injury records")
    return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    est      = pytz.timezone("US/Eastern")
    date_str = datetime.now(est).strftime("%Y-%m-%d")
    os.makedirs(RAW_DIR, exist_ok=True)

    # Try ESPN first, fall back to CBS
    df = fetch_espn_injuries()
    if df is None or df.empty:
        df = fetch_cbs_injuries()

    if df is not None and not df.empty:
        df["scrape_date"] = date_str
        path = os.path.join(RAW_DIR, f"injuries_{date_str}.csv")
        df.to_csv(path, index=False)
        log.info("Saved %d injury records to %s", len(df), path)
    else:
        # Non-fatal — injury data is supplementary, not required for the pipeline
        log.warning("No injury data collected — dashboard will show 'All Clear' for all games")


if __name__ == "__main__":
    main()
