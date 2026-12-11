"""
Centralized configuration for the NBA Game Day Intelligence platform.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# --- AWS ---
AWS_REGION = os.getenv("AWS_REGION", "us-west-2")
S3_RAW_BUCKET = os.getenv("S3_RAW_BUCKET", "nba-dashboard-raw-data-jhk")
S3_ATHENA_RESULTS = os.getenv("S3_ATHENA_RESULTS", "nba-dashboard-athena-results-jhk")
GLUE_DATABASE = "nba_dashboard_db"

# --- APIs ---
ODDS_API_KEY = os.getenv("ODDS_API_KEY")
ODDS_API_BASE = "https://api.the-odds-api.com/v4/sports"
CBS_INJURIES_URL = "https://www.cbssports.com/nba/injuries/"

# --- Data Mode ---
# Controls where agent/data.py loads the slate from.
#   auto  → Try local CSVs first, then Athena, then demo (default)
#   local → Local CSVs only (after running the pipeline locally)
#   live  → Athena only (production)
#   demo  → Synthetic demo data always
DATA_MODE = os.getenv("DATA_MODE", "auto").lower()

# --- Paths ---
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
RAW_DIR = os.path.join(DATA_DIR, "raw")

# --- NBA Team Mapping ---
# Canonical mapping: abbreviation -> (full name, team_id)
NBA_TEAMS = {
    "ATL": ("Atlanta Hawks", 1610612737),
    "BOS": ("Boston Celtics", 1610612738),
    "BKN": ("Brooklyn Nets", 1610612751),
    "CHA": ("Charlotte Hornets", 1610612766),
    "CHI": ("Chicago Bulls", 1610612741),
    "CLE": ("Cleveland Cavaliers", 1610612739),
    "DAL": ("Dallas Mavericks", 1610612742),
    "DEN": ("Denver Nuggets", 1610612743),
    "DET": ("Detroit Pistons", 1610612765),
    "GSW": ("Golden State Warriors", 1610612744),
    "HOU": ("Houston Rockets", 1610612745),
    "IND": ("Indiana Pacers", 1610612754),
    "LAC": ("LA Clippers", 1610612746),
    "LAL": ("Los Angeles Lakers", 1610612747),
    "MEM": ("Memphis Grizzlies", 1610612763),
    "MIA": ("Miami Heat", 1610612748),
    "MIL": ("Milwaukee Bucks", 1610612749),
    "MIN": ("Minnesota Timberwolves", 1610612750),
    "NOP": ("New Orleans Pelicans", 1610612740),
    "NYK": ("New York Knicks", 1610612752),
    "OKC": ("Oklahoma City Thunder", 1610612760),
    "ORL": ("Orlando Magic", 1610612753),
    "PHI": ("Philadelphia 76ers", 1610612755),
    "PHX": ("Phoenix Suns", 1610612756),
    "POR": ("Portland Trail Blazers", 1610612757),
    "SAC": ("Sacramento Kings", 1610612758),
    "SAS": ("San Antonio Spurs", 1610612759),
    "TOR": ("Toronto Raptors", 1610612761),
    "UTA": ("Utah Jazz", 1610612762),
    "WAS": ("Washington Wizards", 1610612764),
}

# Reverse lookups
TEAM_ID_TO_ABBR = {v[1]: k for k, v in NBA_TEAMS.items()}
TEAM_ID_TO_NAME = {v[1]: v[0] for v in NBA_TEAMS.values()}
TEAM_NAME_TO_ABBR = {v[0]: k for k, v in NBA_TEAMS.items()}
TEAM_ABBR_TO_NAME = {k: v[0] for k, v in NBA_TEAMS.items()}
TEAM_ABBR_TO_ID = {k: v[1] for k, v in NBA_TEAMS.items()}

# ESPN's scoreboard abbreviations and series summaries use these short codes
ESPN_SHORT_TO_ABBR = {
    "GS": "GSW", "NY": "NYK", "NO": "NOP", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS",
}

# Common alternate names from scrapers -> canonical abbreviation
TEAM_ALIAS_TO_ABBR = {
    **{v[0]: k for k, v in NBA_TEAMS.items()},
    **{k: k for k in NBA_TEAMS},
    **ESPN_SHORT_TO_ABBR,
    # nicknames ("Knicks", "76ers"); all 30 last words are unique
    **{v[0].split()[-1]: k for k, v in NBA_TEAMS.items()},
    "Trail Blazers": "POR",
    # Odds API uses slightly different names
    "Los Angeles Clippers": "LAC",
    # CBS Sports uses city-only names
    "Atlanta": "ATL", "Boston": "BOS", "Brooklyn": "BKN",
    "Charlotte": "CHA", "Chicago": "CHI", "Cleveland": "CLE",
    "Dallas": "DAL", "Denver": "DEN", "Detroit": "DET",
    "Golden State": "GSW", "Houston": "HOU", "Indiana": "IND",
    "Clippers": "LAC", "Lakers": "LAL",
    "Memphis": "MEM", "Miami": "MIA", "Milwaukee": "MIL",
    "Minnesota": "MIN", "New Orleans": "NOP", "New York": "NYK",
    "Oklahoma City": "OKC", "Orlando": "ORL", "Philadelphia": "PHI",
    "Phoenix": "PHX", "Portland": "POR", "Sacramento": "SAC",
    "San Antonio": "SAS", "Toronto": "TOR", "Utah": "UTA",
    "Washington": "WAS",
}


_ALIAS_LOWER = {k.lower(): v for k, v in TEAM_ALIAS_TO_ABBR.items()}


def resolve_team_abbr(name: str) -> str | None:
    """Resolve a team name, city, nickname, abbreviation or ESPN code
    (case-insensitive) to its canonical abbreviation."""
    return _ALIAS_LOWER.get(str(name).strip().lower())
