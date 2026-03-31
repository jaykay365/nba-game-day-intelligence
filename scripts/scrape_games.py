import os
import pandas as pd
from datetime import datetime, timedelta
import pytz
from nba_api.stats.endpoints import scoreboardv2, teamgamelog
import time

def get_today_games(target_date=None):
    """
    Fetches today's NBA games using nba_api.
    """
    if target_date is None:
         # Use EST since NBA games are usually scheduled in EST
         est = pytz.timezone('US/Eastern')
         target_date = datetime.now(est)
         
    date_str = target_date.strftime('%Y-%m-%d')
    print(f"Fetching games for {date_str}...")
    
    custom_headers = {
        'Host': 'stats.nba.com',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.5',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Referer': 'https://www.nba.com/',
    }
    
    board = scoreboardv2.ScoreboardV2(game_date=date_str, headers=custom_headers, timeout=60)
    games_df = board.get_data_frames()[0]
    
    if games_df.empty:
        print(f"No games found for {date_str}.")
        return None
        
    # Select relevant columns
    cols_to_keep = [
        'GAME_DATE_EST', 'GAME_ID', 'GAME_STATUS_TEXT',
        'HOME_TEAM_ID', 'VISITOR_TEAM_ID'
    ]
    games_clean = games_df[cols_to_keep].copy()
    
    # We also want team names, which we can get from the LineScore table (frame 1)
    linescore = board.get_data_frames()[1]
    
    # Map Team IDs to Team Abbreviations
    team_mapping = dict(zip(linescore['TEAM_ID'], linescore['TEAM_ABBREVIATION']))
    
    games_clean['HOME_TEAM'] = games_clean['HOME_TEAM_ID'].map(team_mapping)
    games_clean['AWAY_TEAM'] = games_clean['VISITOR_TEAM_ID'].map(team_mapping)
    
    return games_clean

def get_team_form(team_id, season='2023-24', n_games=5):
    """
    Fetches the last N games for a given team to calculate form metrics.
    """
    try:
        custom_headers = {
            'Host': 'stats.nba.com',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Referer': 'https://www.nba.com/',
        }
        log = teamgamelog.TeamGameLog(team_id=team_id, season=season, headers=custom_headers, timeout=60)
        df = log.get_data_frames()[0]
        # Team game log is returned in reverse chronological order (newest first)
        recent_games = df.head(n_games)
        
        if recent_games.empty:
            return None
            
        wins = recent_games['WL'].value_counts().get('W', 0)
        losses = recent_games['WL'].value_counts().get('L', 0)
        avg_pts_for = recent_games['PTS'].mean()
        # To get avg pts against, we can calculate it from PTS and PLUS_MINUS
        avg_pts_against = (recent_games['PTS'] - recent_games['PLUS_MINUS']).mean()
        
        return {
            'team_id': team_id,
            f'last_{n_games}_w': wins,
            f'last_{n_games}_l': losses,
            f'last_{n_games}_pts_for': round(avg_pts_for, 1),
            f'last_{n_games}_pts_against': round(avg_pts_against, 1),
            f'last_{n_games}_net_rtg': round(recent_games['PLUS_MINUS'].mean(), 1)
        }
    except Exception as e:
        print(f"Error fetching form for team {team_id}: {e}")
        return None

def main():
    # 1. Fetch Today's Games
    est = pytz.timezone('US/Eastern')
    today = datetime.now(est)
    
    games_df = get_today_games(today)
    
    # Ensure data/raw directory exists
    os.makedirs('data/raw', exist_ok=True)
    date_str = today.strftime('%Y-%m-%d')
    
    if games_df is not None and not games_df.empty:
        games_path = f"data/raw/games_{date_str}.csv"
        games_df.to_csv(games_path, index=False)
        print(f"Saved {len(games_df)} games to {games_path}")
        
        # 2. Fetch Team Form for all teams playing today
        teams_playing = set(games_df['HOME_TEAM_ID'].tolist() + games_df['VISITOR_TEAM_ID'].tolist())
        
        form_data = []
        # Current season (update as needed)
        current_season = '2023-24' 
        # For a production app in March 2026, you would use '2025-26'. 
        # Let's dynamically set it based on current date
        if today.month > 8:
            current_season = f"{today.year}-{str(today.year + 1)[2:]}"
        else:
            current_season = f"{today.year - 1}-{str(today.year)[2:]}"
            
        for team_id in teams_playing:
            form = get_team_form(team_id, season=current_season)
            if form:
                form_data.append(form)
            time.sleep(0.6) # Rate limiting mitigation for nba_api
            
        if form_data:
            form_df = pd.DataFrame(form_data)
            # add date to form df
            form_df['date'] = date_str
            form_path = f"data/raw/form_{date_str}.csv"
            form_df.to_csv(form_path, index=False)
            print(f"Saved team form features to {form_path}")

if __name__ == "__main__":
    main()