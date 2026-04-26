"""
Orchestrator for the NBA Game Day Intelligence data pipeline.

Executes the full ELT sequence:
  1. Extract — Scrape games, odds, and injuries
  2. Load — Upload raw CSVs to S3 data lake
  3. Transform — Run dbt models (staging → mart)
"""
import subprocess
import os
import sys
import logging
import glob
from datetime import datetime
import pytz

# Add project root to path so config is importable regardless of working directory
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
from config import RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


def get_python():
    """Resolve the Python executable (prefer .venv, then venv, then system)."""
    for candidate in [".venv/bin/python", "venv/bin/python"]:
        path = os.path.join(PROJECT_ROOT, candidate)
        if os.path.exists(path):
            return path
    return sys.executable


def run_step(script: str, critical: bool = True) -> bool:
    """Run a pipeline step as a subprocess."""
    log.info("Running %s...", script)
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
            log.error("Pipeline halted — %s is a critical step", script)
        return False


def run_dbt():
    """Run dbt transformations."""
    log.info("Running dbt models...")
    try:
        subprocess.run(
            ["dbt", "run", "--project-dir", "nba_dbt", "--profiles-dir", "nba_dbt"],
            check=True, cwd=PROJECT_ROOT,
        )
        log.info("dbt models updated successfully")

        log.info("Running dbt tests...")
        subprocess.run(
            ["dbt", "test", "--project-dir", "nba_dbt", "--profiles-dir", "nba_dbt"],
            check=True, cwd=PROJECT_ROOT,
        )
        log.info("dbt tests passed")
    except FileNotFoundError:
        log.error("dbt not found — install with: pip install dbt-athena-community")
    except subprocess.CalledProcessError as e:
        log.warning("dbt step had issues: %s", e)


def main():
    est = pytz.timezone("US/Eastern")
    now = datetime.now(est)
    log.info("=" * 50)
    log.info("NBA Game Day Intelligence Pipeline")
    log.info("Started: %s", now.strftime("%Y-%m-%d %H:%M:%S %Z"))
    log.info("=" * 50)

    # Extract — all steps run independently; games failure won't block odds/injuries
    games_ok = run_step("scrape_games.py", critical=False)
    if not games_ok:
        log.warning("Games scrape failed — odds and injuries will still run. Dashboard will use demo mode.")
    run_step("scrape_odds.py", critical=False)
    run_step("scrape_injuries.py", critical=False)

    # Load — only upload if at least one file was collected
    raw_files = glob.glob(os.path.join(RAW_DIR, "*.csv"))
    if not raw_files:
        log.error("No raw files to upload — skipping S3 and dbt steps")
        return
    if not run_step("upload_to_s3.py", critical=True):
        return

    # Transform
    run_dbt()

    log.info("=" * 50)
    log.info("Pipeline complete: %s", datetime.now(est).strftime("%H:%M:%S %Z"))
    log.info("=" * 50)


if __name__ == "__main__":
    main()
