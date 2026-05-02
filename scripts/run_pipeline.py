"""
Local pipeline runner: scrape -> upload to S3 -> run dbt.

Useful for testing end-to-end on your laptop. The GitHub Actions
workflow runs the same scripts directly so it doesn't need this.
"""
import subprocess
import os
import sys
import logging
import glob
from datetime import datetime
import pytz

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
from config import RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


def get_python():
    """Use the project venv if present, otherwise the current interpreter."""
    for candidate in [".venv/bin/python", "venv/bin/python"]:
        path = os.path.join(PROJECT_ROOT, candidate)
        if os.path.exists(path):
            return path
    return sys.executable


def run_step(script: str, critical: bool = True) -> bool:
    log.info("running %s", script)
    try:
        result = subprocess.run(
            [get_python(), os.path.join(PROJECT_ROOT, "scripts", script)],
            capture_output=True, text=True, check=True,
            cwd=PROJECT_ROOT,
        )
        if result.stdout.strip():
            for line in result.stdout.strip().split("\n"):
                log.info("  %s", line)
        return True
    except subprocess.CalledProcessError as e:
        log.error("FAILED %s:\n%s", script, e.stderr)
        if critical:
            log.error("halted; %s is required", script)
        return False


def run_dbt():
    log.info("running dbt")
    try:
        subprocess.run(
            ["dbt", "run", "--project-dir", "nba_dbt", "--profiles-dir", "nba_dbt"],
            check=True, cwd=PROJECT_ROOT,
        )
        log.info("dbt run ok")

        log.info("running dbt tests")
        subprocess.run(
            ["dbt", "test", "--project-dir", "nba_dbt", "--profiles-dir", "nba_dbt"],
            check=True, cwd=PROJECT_ROOT,
        )
        log.info("dbt tests ok")
    except FileNotFoundError:
        log.error("dbt not installed (pip install dbt-athena-community)")
    except subprocess.CalledProcessError as e:
        log.warning("dbt step had issues: %s", e)


def main():
    est = pytz.timezone("US/Eastern")
    now = datetime.now(est)
    log.info("=" * 50)
    log.info("NBA pipeline")
    log.info("started: %s", now.strftime("%Y-%m-%d %H:%M:%S %Z"))
    log.info("=" * 50)

    # scrapes are independent; one failing is fine
    games_ok = run_step("scrape_games.py", critical=False)
    if not games_ok:
        log.warning("games scrape failed; dashboard will fall back to demo mode")
    run_step("scrape_odds.py", critical=False)
    run_step("scrape_injuries.py", critical=False)

    # only bother with S3 + dbt if we got something
    raw_files = glob.glob(os.path.join(RAW_DIR, "*.csv"))
    if not raw_files:
        log.error("no raw files, skipping upload and dbt")
        return
    if not run_step("upload_to_s3.py", critical=True):
        return

    run_dbt()

    log.info("=" * 50)
    log.info("done: %s", datetime.now(est).strftime("%H:%M:%S %Z"))
    log.info("=" * 50)


if __name__ == "__main__":
    main()
