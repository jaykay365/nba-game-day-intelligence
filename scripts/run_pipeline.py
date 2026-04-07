import subprocess
import os
import sys
from datetime import datetime
import pytz

def get_python_executable():
    """Returns the path to the virtual environment python if it exists, else sys.executable."""
    venv_python = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'venv', 'bin', 'python')
    if os.path.exists(venv_python):
        return venv_python
    return sys.executable

def run_script(script_name):
    """Runs a python script as a subprocess and captures output."""
    print(f"\n>>> Running {script_name}...")
    try:
        python_exe = get_python_executable()
        result = subprocess.run([python_exe, f"scripts/{script_name}"], 
                                capture_output=True, text=True, check=True)
        print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"ERROR running {script_name}:")
        print(e.stderr)
        return False

def main():
    est = pytz.timezone('US/Eastern')
    today = datetime.now(est).strftime('%Y-%m-%d %H:%M:%S')
    print(f"==========================================")
    print(f"NBA Game Day Intelligence Pipeline")
    print(f"Execution Start: {today}")
    print(f"==========================================")

    # 1. Scrape Games (NBA API)
    if not run_script("scrape_games.py"):
        print("Pipeline halted: Failed to scrape games.")
        return

    # 2. Scrape Odds (The Odds API)
    if not run_script("scrape_odds.py"):
        print("Pipeline continuation warning: Failed to scrape odds (Check API Key).")

    # 3. Scrape Injuries (CBS Scraper)
    if not run_script("scrape_injuries.py"):
        print("Pipeline continuation warning: Failed to scrape injuries.")

    # 4. Upload to S3 (Data Lake Ingestion)
    if not run_script("upload_to_s3.py"):
        print("Pipeline halted: Failed to upload data to S3.")
        return

    print(f"\n==========================================")
    print(f"Pipeline Execution Complete.")
    print(f"==========================================")
    
    print(f"\n>>> Triggering dbt models update...")
    try:
        subprocess.run(["dbt", "run", "--project-dir", "nba_dbt", "--profiles-dir", "nba_dbt"], check=True)
        print("✅ dbt models successfully updated.")
    except Exception as e:
        print(f"⚠️ dbt run failed: {e}")
        print("Please run `dbt run` manually in the nba_dbt directory.")

if __name__ == "__main__":
    main()
