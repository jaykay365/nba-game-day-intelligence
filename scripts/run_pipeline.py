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
from datetime import datetime
import pytz

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_python():
    """Resolve the Python executable (prefer venv)."""
    venv = os.path.join(PROJECT_ROOT, "venv", "bin", "python")
    return venv if os.path.exists(venv) else sys.executable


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

    # Extract
    if not run_step("scrape_games.py", critical=True):
        return
    run_step("scrape_odds.py", critical=False)
    run_step("scrape_injuries.py", critical=False)

    # Load
    if not run_step("upload_to_s3.py", critical=True):
        return

    # Transform
    run_dbt()

    log.info("=" * 50)
    log.info("Pipeline complete: %s", datetime.now(est).strftime("%H:%M:%S %Z"))
    log.info("=" * 50)


if __name__ == "__main__":
    main()
