import pandas as pd
from datetime import datetime
import pytz

def generate_mock_games():
    est = pytz.timezone('US/Eastern')
    today = datetime.now(est)
    date_str = today.strftime('%Y-%m-%d')
    
    # Read the odds to match teams exactly
    odds = pd.read_csv(f"data/raw/odds_{date_str}.csv")
    
    games = []
    for i, row in odds.iterrows():
        games.append({
            'GAME_DATE_EST': date_str,
            'GAME_ID': f'0022300{i:03d}',
            'GAME_STATUS_TEXT': 'Preview',
            'HOME_TEAM_ID': f'16106127{i:02d}',
            'VISITOR_TEAM_ID': f'16106128{i:02d}',
            'HOME_TEAM': row['home_team'],
            'AWAY_TEAM': row['away_team']
        })
        
    df = pd.DataFrame(games)
    output_path = f"data/raw/games_{date_str}.csv"
    df.to_csv(output_path, index=False)
    print(f"Mocked {len(df)} games to {output_path}")

if __name__ == "__main__":
    generate_mock_games()
