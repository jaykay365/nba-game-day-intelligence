import os
import requests
import pandas as pd
from datetime import datetime
import pytz
from dotenv import load_dotenv

load_dotenv()

def fetch_nba_odds(api_key):
    """
    Fetches NBA odds from The Odds API.
    Provides moneyline, spreads, and totals.
    """
    SPORT = 'basketball_nba'
    REGIONS = 'us'
    MARKETS = 'h2h,spreads,totals'
    ODDS_FORMAT = 'american'
    DATE_FORMAT = 'iso'

    print("Fetching NBA odds from The Odds API...")
    url = f'https://api.the-odds-api.com/v4/sports/{SPORT}/odds/?apiKey={api_key}&regions={REGIONS}&markets={MARKETS}&oddsFormat={ODDS_FORMAT}&dateFormat={DATE_FORMAT}'
    
    response = requests.get(url)
    
    if response.status_code != 200:
        print(f"Failed to fetch odds. Status code: {response.status_code}\n{response.text}")
        return None

    data = response.json()
    
    odds_list = []
    
    for game in data:
        game_id = game['id']
        home_team = game['home_team']
        away_team = game['away_team']
        commence_time = game['commence_time']
        
        # Taking the first available bookmaker for simplicity (e.g. DraftKings if available)
        if not game['bookmakers']:
            continue
            
        # Try to find DraftKings, else take the first one
        bookmaker = next((bm for bm in game['bookmakers'] if bm['key'] == 'draftkings'), game['bookmakers'][0])
        bookmaker_name = bookmaker['title']
        
        moneyline_home = None
        moneyline_away = None
        spread_home = None
        spread_away = None
        over = None
        under = None
        
        for market in bookmaker['markets']:
            if market['key'] == 'h2h':
                for outcome in market['outcomes']:
                    if outcome['name'] == home_team:
                        moneyline_home = outcome['price']
                    elif outcome['name'] == away_team:
                        moneyline_away = outcome['price']
                        
            elif market['key'] == 'spreads':
                for outcome in market['outcomes']:
                    if outcome['name'] == home_team:
                        spread_home = outcome.get('point')
                    elif outcome['name'] == away_team:
                        spread_away = outcome.get('point')
                        
            elif market['key'] == 'totals':
                for outcome in market['outcomes']:
                    if outcome['name'] == 'Over':
                        over = outcome.get('point')
                    elif outcome['name'] == 'Under':
                        under = outcome.get('point')

        odds_list.append({
            'game_id_txt': game_id,
            'commence_time': commence_time,
            'home_team': home_team,
            'away_team': away_team,
            'bookmaker': bookmaker_name,
            'ml_home': moneyline_home,
            'ml_away': moneyline_away,
            'spread_home': spread_home,
            'spread_away': spread_away,
            'total_over': over,
            'total_under': under
        })

    return pd.DataFrame(odds_list)


def main():
    api_key = os.environ.get('ODDS_API_KEY')
    if not api_key:
        print("ERROR: ODDS_API_KEY environment variable not set. Please set it in a .env file.")
        return

    est = pytz.timezone('US/Eastern')
    today = datetime.now(est)
    date_str = today.strftime('%Y-%m-%d')
    
    df = fetch_nba_odds(api_key)
    
    if df is not None and not df.empty:
        os.makedirs('data/raw', exist_ok=True)
        # Add scrape timestamp
        df['scrape_timestamp'] = datetime.now(est).isoformat()
        
        output_path = f"data/raw/odds_{date_str}.csv"
        df.to_csv(output_path, index=False)
        print(f"Saved {len(df)} games' odds to {output_path}")
    else:
        print("No odds available or scraping failed.")

if __name__ == '__main__':
    main()
