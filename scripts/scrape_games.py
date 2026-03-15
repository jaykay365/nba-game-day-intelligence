import requests
from bs4 import BeautifulSoup
import pandas as pd
import os

# start and end year


start_year = 2016
end_year = 2024

season_months = ["october", 'november', 'december', 'january', 'february', 'march', 'april', 'may', 'june']

for mon in season_months:
    # Set target URL for one month of NBA 2023 season
    url = f"https://www.basketball-reference.com/leagues/NBA_2023_games-{mon}.html"

    # Send HTTP request
    response = requests.get(url)
    soup = BeautifulSoup(response.content, "html.parser")

    # Find the schedule table
    table = soup.find("table", id="schedule")

    
# Set target URL for one month of NBA 2023 season (e.g. October)
url = "https://www.basketball-reference.com/leagues/NBA_2023_games-october.html"

# Send HTTP request
response = requests.get(url)
soup = BeautifulSoup(response.content, "html.parser")

# Find the schedule table
table = soup.find("table", id="schedule")

# Extract headers
headers = [th.get_text() for th in table.find("thead").find_all("th")][1:]  # skip rank column

# Extract game rows
data = []
for row in table.find("tbody").find_all("tr"):
    if row.get("class") and "thead" in row.get("class"):
        continue  # skip sub-headers inside tbody
    cells = [td.get_text() for td in row.find_all("td")]
    if cells:
        data.append(cells)

# Create DataFrame
df = pd.DataFrame(data, columns=headers)
# print(f"DataFrame content:\n{df}")
# print(f"DataFrame shape:\n{df.shape}")

# Save to CSV
output_path = "/Users/junghoonkim/nba-predictor/data/raw/nba_2023_october_games.csv"

try:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"Saved {len(df)} games to {output_path}")
except Exception as e:
    print("Failed to save CSV file:", e)

# print(f"Current working directory: {os.getcwd()}")