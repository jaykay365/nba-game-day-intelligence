"""
High-fidelity demonstration dataset for portfolio review.

Generates realistic NBA game day data so the dashboard is fully functional
without AWS credentials. All statistics are modeled on real NBA distributions.
"""
import pandas as pd
import numpy as np
from datetime import datetime
import pytz

from config import NBA_TEAMS, TEAM_ABBR_TO_ID, TEAM_ABBR_TO_NAME


# Realistic 2025-26 season team profiles: (tier, off_rtg, def_rtg, pace)
TEAM_PROFILES = {
    "BOS": ("contender", 118.5, 108.2, 99.1),
    "OKC": ("contender", 117.8, 107.5, 100.3),
    "CLE": ("contender", 116.2, 107.0, 96.8),
    "NYK": ("contender", 115.9, 109.1, 98.2),
    "DEN": ("playoff", 115.4, 110.5, 97.6),
    "MIL": ("playoff", 116.1, 111.3, 99.7),
    "DAL": ("playoff", 114.8, 110.8, 98.9),
    "MIN": ("playoff", 113.2, 108.9, 96.4),
    "PHX": ("playoff", 114.1, 111.7, 99.5),
    "LAL": ("playoff", 113.5, 111.2, 98.0),
    "GSW": ("competitive", 112.8, 112.0, 100.2),
    "MIA": ("competitive", 111.9, 110.4, 96.1),
    "IND": ("competitive", 115.0, 113.2, 102.8),
    "SAC": ("competitive", 113.7, 112.5, 100.7),
    "PHI": ("competitive", 112.4, 111.8, 97.3),
    "LAC": ("competitive", 111.2, 110.9, 97.0),
    "HOU": ("competitive", 112.0, 111.0, 97.5),
    "MEM": ("competitive", 112.5, 112.8, 101.2),
    "ORL": ("competitive", 110.8, 109.5, 95.8),
    "CHI": ("rebuilding", 109.5, 113.8, 98.4),
    "ATL": ("rebuilding", 111.2, 114.1, 100.1),
    "NOP": ("rebuilding", 110.0, 113.5, 98.8),
    "TOR": ("rebuilding", 108.8, 113.2, 99.0),
    "SAS": ("rebuilding", 109.2, 114.5, 99.3),
    "POR": ("rebuilding", 110.5, 115.0, 100.5),
    "CHA": ("rebuilding", 107.8, 114.8, 97.2),
    "BKN": ("rebuilding", 108.0, 115.2, 98.5),
    "UTA": ("rebuilding", 108.5, 114.0, 97.8),
    "DET": ("rebuilding", 109.0, 114.3, 98.1),
    "WAS": ("rebuilding", 107.2, 115.8, 99.5),
}

# Realistic injury data for demonstration
DEMO_INJURIES = [
    ("LAL", "Anthony Davis", "PF/C", "Day-To-Day", "Left knee soreness"),
    ("LAL", "Gabe Vincent", "SG", "Out", "Left knee surgery"),
    ("GSW", "Andrew Wiggins", "SF", "Questionable", "Right ankle sprain"),
    ("BOS", "Kristaps Porzingis", "C", "Out", "Right ankle surgery recovery"),
    ("BOS", "Jrue Holiday", "SG", "Probable", "Right knee management"),
    ("NYK", "Mitchell Robinson", "C", "Out", "Left ankle surgery"),
    ("DEN", "Aaron Gordon", "PF", "Questionable", "Right calf strain"),
    ("MIL", "Khris Middleton", "SF", "Out", "Right ankle surgery"),
    ("MIL", "Damian Lillard", "PG", "Probable", "Right calf management"),
    ("DAL", "Luka Doncic", "PG", "Day-To-Day", "Left knee tendinopathy"),
    ("PHX", "Bradley Beal", "SG", "Out", "Left hip strain"),
    ("MIN", "Karl-Anthony Towns", "C", "Probable", "Right knee management"),
    ("PHI", "Joel Embiid", "C", "Out", "Left knee management"),
    ("PHI", "Robert Covington", "PF", "Day-To-Day", "Right knee soreness"),
    ("MIA", "Jimmy Butler", "SF", "Questionable", "Right knee inflammation"),
    ("CHI", "Lonzo Ball", "PG", "Out", "Left knee surgery"),
    ("NOP", "Zion Williamson", "PF", "Out", "Left hamstring strain"),
    ("SAS", "Devin Vassell", "SG", "Day-To-Day", "Right knee soreness"),
]


def _generate_form(abbr: str, rng: np.random.Generator) -> dict:
    """Generate realistic last-5 form stats for a team."""
    tier = TEAM_PROFILES[abbr][0]
    base_win_rate = {"contender": 0.72, "playoff": 0.58, "competitive": 0.46, "rebuilding": 0.32}[tier]

    wins = int(rng.binomial(5, base_win_rate))
    losses = 5 - wins
    off_rtg = TEAM_PROFILES[abbr][1] + rng.normal(0, 2.5)
    def_rtg = TEAM_PROFILES[abbr][2] + rng.normal(0, 2.5)
    net_rtg = off_rtg - def_rtg
    pts_for = round(off_rtg * TEAM_PROFILES[abbr][3] / 100 + rng.normal(0, 3), 1)
    pts_against = round(def_rtg * TEAM_PROFILES[abbr][3] / 100 + rng.normal(0, 3), 1)

    # Column names match the CSV output from scrape_games.py (team_id, last_5_*)
    return {
        "team_id":           TEAM_ABBR_TO_ID[abbr],
        "team_abbr":         abbr,
        "last_5_w":          wins,
        "last_5_l":          losses,
        "last_5_pts_for":    pts_for,
        "last_5_pts_against":pts_against,
        "last_5_net_rtg":    round(net_rtg, 1),
        "off_rtg":           round(off_rtg, 1),
        "def_rtg":           round(def_rtg, 1),
        "pace":              TEAM_PROFILES[abbr][3],
    }


def _generate_spread(home_abbr: str, away_abbr: str, rng: np.random.Generator) -> float:
    """Generate realistic point spread based on team profiles."""
    home_net = TEAM_PROFILES[home_abbr][1] - TEAM_PROFILES[home_abbr][2]
    away_net = TEAM_PROFILES[away_abbr][1] - TEAM_PROFILES[away_abbr][2]
    home_court = 3.2
    raw = -(home_net - away_net + home_court) + rng.normal(0, 0.5)
    return round(raw * 2) / 2  # Round to nearest 0.5


def _spread_to_moneyline(spread: float) -> tuple[int, int]:
    """Convert spread to approximate moneylines."""
    if abs(spread) < 1:
        return -110, -110
    fav_ml = int(-110 - abs(spread) * 18)
    dog_ml = int(100 + abs(spread) * 16)
    fav_ml = max(fav_ml, -800)
    dog_ml = min(dog_ml, 600)
    return (fav_ml, dog_ml) if spread < 0 else (dog_ml, fav_ml)


def generate_demo_slate(n_games: int = 7, seed: int = None) -> dict:
    """
    Generate a complete demo game day slate.

    Returns dict with keys: games, odds, injuries, form — each a DataFrame.
    """
    if seed is None:
        est = pytz.timezone("US/Eastern")
        seed = int(datetime.now(est).strftime("%Y%m%d"))
    rng = np.random.default_rng(seed)

    # Select matchups — pick pairs that are interesting
    matchup_pool = [
        ("LAL", "GSW"), ("BOS", "NYK"), ("MIL", "CLE"),
        ("DEN", "PHX"), ("DAL", "MIN"), ("PHI", "MIA"),
        ("OKC", "SAC"), ("LAC", "HOU"), ("CHI", "IND"),
        ("ATL", "ORL"), ("MEM", "SAS"), ("NOP", "POR"),
    ]
    rng.shuffle(matchup_pool)
    matchups = matchup_pool[:n_games]

    # Tip-off times (ET)
    tip_times = ["7:00 PM ET", "7:30 PM ET", "8:00 PM ET", "8:00 PM ET",
                 "8:30 PM ET", "9:00 PM ET", "9:30 PM ET", "10:00 PM ET", "10:30 PM ET"]

    est = pytz.timezone("US/Eastern")
    today = datetime.now(est).strftime("%Y-%m-%d")

    games = []
    odds = []
    form_records = []
    teams_seen = set()

    for i, (away, home) in enumerate(matchups):
        game_id = f"002260{900 + i}"
        spread_away = _generate_spread(home, away, rng)
        total = round(
            (TEAM_PROFILES[home][3] + TEAM_PROFILES[away][3]) / 2
            * (TEAM_PROFILES[home][1] + TEAM_PROFILES[away][1]) / 200
            + rng.normal(0, 3),
            1,
        )
        total = round(total * 2) / 2
        ml_home, ml_away = _spread_to_moneyline(spread_away)

        games.append({
            "game_id": game_id,
            "game_date": today,
            "game_status": tip_times[i % len(tip_times)],
            "home_team_id": TEAM_ABBR_TO_ID[home],
            "away_team_id": TEAM_ABBR_TO_ID[away],
            "home_team": TEAM_ABBR_TO_NAME[home],
            "away_team": TEAM_ABBR_TO_NAME[away],
            "home_abbr": home,
            "away_abbr": away,
        })

        odds.append({
            "game_id": game_id,
            "commence_time": f"{today}T{19 + i % 4}:00:00Z",
            "home_team": TEAM_ABBR_TO_NAME[home],
            "away_team": TEAM_ABBR_TO_NAME[away],
            "bookmaker": "DraftKings",
            "moneyline_home": ml_home,
            "moneyline_away": ml_away,
            "spread_home": -spread_away,
            "spread_away": spread_away,
            "total_over": total,
            "total_under": total,
        })

        for abbr in (home, away):
            if abbr not in teams_seen:
                teams_seen.add(abbr)
                form_records.append(_generate_form(abbr, rng))

    # Injuries for teams playing
    injury_records = []
    for team, player, pos, status, desc in DEMO_INJURIES:
        if team in teams_seen:
            injury_records.append({
                "team_abbr": team,
                "team_name": TEAM_ABBR_TO_NAME[team],
                "player_name": player,
                "position": pos,
                "injury_status": status,
                "injury_description": desc,
                "scrape_date": today,
            })

    return {
        "games": pd.DataFrame(games),
        "odds": pd.DataFrame(odds),
        "injuries": pd.DataFrame(injury_records),
        "form": pd.DataFrame(form_records),
    }
