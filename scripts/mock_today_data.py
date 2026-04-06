import pandas as pd
import os
from datetime import datetime
import pytz

def generate_mock_data():
    est = pytz.timezone('US/Eastern')
    today_str = "2026-04-05"
    
    print(f"Generating high-fidelity mock data for {today_str}...")
    
    # 1. Mock Games
    games = [
        {"GAME_DATE_EST": today_str, "GAME_ID": "0022300001", "GAME_STATUS_TEXT": "7:30 PM", "HOME_TEAM_ID": "1610612747", "VISITOR_TEAM_ID": "1610612744", "HOME_TEAM": "Los Angeles Lakers", "AWAY_TEAM": "Golden State Warriors"},
        {"GAME_DATE_EST": today_str, "GAME_ID": "0022300002", "GAME_STATUS_TEXT": "8:00 PM", "HOME_TEAM_ID": "1610612738", "VISITOR_TEAM_ID": "1610612752", "HOME_TEAM": "Boston Celtics", "AWAY_TEAM": "New York Knicks"},
        {"GAME_DATE_EST": today_str, "GAME_ID": "0022300003", "GAME_STATUS_TEXT": "8:30 PM", "HOME_TEAM_ID": "1610612741", "VISITOR_TEAM_ID": "1610612749", "HOME_TEAM": "Chicago Bulls", "AWAY_TEAM": "Milwaukee Bucks"},
        {"GAME_DATE_EST": today_str, "GAME_ID": "0022300004", "GAME_STATUS_TEXT": "9:00 PM", "HOME_TEAM_ID": "161061275 Phoenix Suns", "VISITOR_TEAM_ID": "1610612743", "HOME_TEAM": "Phoenix Suns", "AWAY_TEAM": "Denver Nuggets"},
        {"GAME_DATE_EST": today_str, "GAME_ID": "0022300005", "GAME_STATUS_TEXT": "10:00 PM", "HOME_TEAM_ID": "1610612746", "VISITOR_TEAM_ID": "1610612755", "HOME_TEAM": "LA Clippers", "AWAY_TEAM": "Philadelphia 76ers"},
        {"GAME_DATE_EST": today_str, "GAME_ID": "0022300006", "GAME_STATUS_TEXT": "10:30 PM", "HOME_TEAM_ID": "1610612742", "VISITOR_TEAM_ID": "1610612750", "HOME_TEAM": "Dallas Mavericks", "AWAY_TEAM": "Minnesota Timberwolves"}
    ]
    pd.DataFrame(games).to_csv(f"data/raw/games_{today_str}.csv", index=False)
    
    # 2. Mock Odds
    odds = [
        {"game_id_txt": "1", "commence_time": f"{today_str}T19:30:00Z", "home_team": "Los Angeles Lakers", "away_team": "Golden State Warriors", "bookmaker": "DraftKings", "ml_home": -150, "ml_away": 130, "spread_home": -3.5, "spread_away": 3.5, "total_over": 228.5, "scrape_timestamp": datetime.now(est).isoformat()},
        {"game_id_txt": "2", "commence_time": f"{today_str}T20:00:00Z", "home_team": "Boston Celtics", "away_team": "New York Knicks", "bookmaker": "DraftKings", "ml_home": -300, "ml_away": 240, "spread_home": -7.5, "spread_away": 7.5, "total_over": 215.0, "scrape_timestamp": datetime.now(est).isoformat()},
        {"game_id_txt": "3", "commence_time": f"{today_str}T20:30:00Z", "home_team": "Chicago Bulls", "away_team": "Milwaukee Bucks", "bookmaker": "DraftKings", "ml_home": 180, "ml_away": -220, "spread_home": 5.5, "spread_away": -5.5, "total_over": 232.0, "scrape_timestamp": datetime.now(est).isoformat()}
    ]
    # (Add more as needed)
    pd.DataFrame(odds).to_csv(f"data/raw/odds_{today_str}.csv", index=False)
    
    # 3. Mock Injuries (To trigger insights)
    injuries = [
        {"Team": "Lakers", "Player": "LeBron James", "Position": "SF", "Status": "Out", "scrape_date": today_str},
        {"Team": "Lakers", "Player": "Anthony Davis", "Position": "C", "Status": "Out", "scrape_date": today_str},
        {"Team": "Warriors", "Player": "Stephen Curry", "Position": "PG", "Status": "Questionable", "scrape_date": today_str},
        {"Team": "Knicks", "Player": "Jalen Brunson", "Position": "PG", "Status": "Out", "scrape_date": today_str},
        {"Team": "Bucks", "Player": "Giannis Antetokounmpo", "Position": "PF", "Status": "Out", "scrape_date": today_str}
    ]
    pd.DataFrame(injuries).to_csv(f"data/raw/injuries_{today_str}.csv", index=False)
    
    print("Mock data generated successfully in data/raw/")

if __name__ == "__main__":
    os.makedirs("data/raw", exist_ok=True)
    generate_mock_data()
