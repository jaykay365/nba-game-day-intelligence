import os
import requests
from bs4 import BeautifulSoup
import pandas as pd
from datetime import datetime
import pytz

def scrape_cbs_injuries():
    print("Scraping injuries from CBS Sports...")
    url = "https://www.cbssports.com/nba/injuries/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    
    response = requests.get(url, headers=headers)
    if response.status_code != 200:
        print(f"Failed to fetch CBS Sports injuries. Status code: {response.status_code}")
        return None
        
    soup = BeautifulSoup(response.content, "html.parser")
    teams_divs = soup.find_all("div", class_="TableBaseWrapper")
    
    injuries_data = []
    
    for div in teams_divs:
        # Extract team name
        team_name_tag = div.find("span", class_="TeamName")
        if not team_name_tag:
            continue
        team_name = team_name_tag.get_text(strip=True)
        
        # Extract injury table rows
        rows = div.find("tbody").find_all("tr")
        for row in rows:
            cols = row.find_all("td")
            if len(cols) >= 4:
                # 0: Player, 1: Position, 2: Updated, 3: Injury/Status
                player_name = cols[0].get_text(strip=True)
                position = cols[1].get_text(strip=True)
                updated = cols[2].get_text(strip=True)
                status = cols[3].get_text(strip=True)
                
                injuries_data.append({
                    "Team": team_name,
                    "Player": player_name,
                    "Position": position,
                    "Updated": updated,
                    "Status": status
                })
                
    return pd.DataFrame(injuries_data)

def main():
    est = pytz.timezone('US/Eastern')
    today = datetime.now(est)
    date_str = today.strftime('%Y-%m-%d')
    
    df = scrape_cbs_injuries()
    
    if df is not None and not df.empty:
        os.makedirs('data/raw', exist_ok=True)
        df['scrape_date'] = date_str
        output_path = f"data/raw/injuries_{date_str}.csv"
        df.to_csv(output_path, index=False)
        print(f"Saved {len(df)} injuries to {output_path}")
    else:
        print("No injuries found or scraping failed.")

if __name__ == "__main__":
    main()
