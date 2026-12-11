# CLAUDE.md

## Commands
```bash
# Run the dashboard (no credentials needed — starts in demo mode)
streamlit run app.py

# Run the full ELT pipeline locally (requires .env with AWS + ODDS_API_KEY)
python scripts/run_pipeline.py

# Run individual pipeline steps
python scripts/scrape_games.py      # ESPN scoreboard → data/raw/games_<date>.csv
python scripts/scrape_odds.py       # The Odds API → data/raw/odds_<date>.csv
python scripts/scrape_injuries.py   # ESPN injuries → data/raw/injuries_<date>.csv
python scripts/upload_to_s3.py      # Push data/raw/*.csv to S3

# dbt (run from project root; profiles.yml lives in nba_dbt/)
dbt run  --project-dir nba_dbt --profiles-dir nba_dbt
dbt test --project-dir nba_dbt --profiles-dir nba_dbt

# One-time AWS setup
python scripts/init_athena.py

# Tests (pip install -r requirements-dev.txt first)
pytest -q

# Backtest the form+rest signal on real completed games
python models/backtest.py --days 200          # writes data/backtest_*.csv
python models/backtest.py --days 200 --fit    # calibration grid search
```

Unit tests live in `tests/` (model math, config mappings, demo schema parity); CI runs them before the pipeline. Dependencies are in `.venv` (primary) or `venv`.

## Architecture
The pipeline is a linear ELT chain with three distinct runtime modes:

```
ESPN / The Odds API
    → scripts/scrape_*.py       (raw CSVs to data/raw/)
    → scripts/upload_to_s3.py   (raw CSVs → S3 raw zone)
    → dbt (Athena)              (stg_* views → marts_daily_slate table)
    → app.py                    (Streamlit dashboard)
```

**Data mode** (`DATA_MODE` env var, default `auto`) controls what the dashboard reads:
- `demo` — always use `data_demo.py` synthetic slate; no credentials needed
- `local` — read today's `data/raw/*.csv` directly
- `live` — query Athena for `marts_daily_slate`
- `auto` — try local → Athena → demo in order

The `load_data()` function in `app.py` handles this routing and returns a `(data, source_label)` tuple passed through the whole render path.

## Key design decisions

**Two data shapes flow into the dashboard.** Local/demo mode returns a `dict` of four DataFrames (`games`, `odds`, `injuries`, `form`) that must be joined in Python by `enrich_with_predictions()`. Athena/live mode returns a single pre-joined DataFrame (`marts_daily_slate`). `enrich_with_predictions()` handles both branches — the `source` argument gates which path runs.

**Column name duality.** The raw ESPN CSV uses uppercase column names (`HOME_TEAM`, `VISITOR_TEAM_ID`, `GAME_STATUS_TEXT`). The demo generator and the Athena mart use lowercase (`home_abbr`, `away_team_id`, `game_status`). `enrich_with_predictions()` detects which convention is present with `if "HOME_TEAM" in games_df.columns` guards.

**Win probability model** (`models/win_probability.py`): pure NumPy, no sklearn. Blends spread (65%) and vig-removed moneyline (35%), then adds a form+injury differential capped at ±10 pp and a rest/back-to-back differential (±1.5 pp). Flags an "edge" when model diverges from market by >3 pp, and converts edges to expected value per $100 plus quarter-Kelly stake suggestions. `models/backtest.py` validates the non-market signal against real completed games and writes `data/backtest_*.csv`, which the dashboard's Model Performance section reads.

**Schema evolution is append-only.** The Glue raw tables map CSV columns positionally (OpenCSVSerde), so new scraper fields (`SEASON_TYPE`, `GAME_NOTE`, `SERIES_SUMMARY`, `HOME_SCORE`, `AWAY_SCORE` on games; `rest_days` on form) are always appended at the end of the CSV. Adding a column mid-row would silently shift every column after it. After adding columns, re-run `python scripts/init_athena.py` once to refresh the DDL.

**Playoff metadata drives the banner.** The dashboard's gold playoff banner and series pill are data-driven from the scraped `game_note`/`series_summary` fields (ESPN provides these), never hardcoded. ESPN uses short codes (NY, GS, SA, NO) in series summaries; `_normalize_series()` in `app.py` maps them to canonical abbreviations.

**Team identity** is always the 3-letter abbreviation. `config.py` is the single source of truth and exports several reverse-lookup dicts (`TEAM_ABBR_TO_NAME`, `TEAM_ABBR_TO_ID`, `TEAM_ALIAS_TO_ABBR`, etc.). Use `resolve_team_abbr()` to normalize any incoming team name to an abbreviation.

**dbt targets Athena** via `dbt-athena-community`. The `nba_dbt/profiles.yml` hardcodes the S3 staging bucket and `us-west-2`; change these if using a different region/bucket. Staging models are views; the mart (`marts_daily_slate`) materializes as a Parquet table.

**CI** (`.github/workflows/daily_pipeline.yml`) runs on a cron at 11 AM ET. It calls the same scripts directly (not `run_pipeline.py`). dbt failures are non-fatal — the workflow warns but does not block.

## Environment variables

Copy `.env.example` to `.env` for local development:

| Variable | Purpose |
|---|---|
| `ODDS_API_KEY` | The Odds API free-tier key |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | AWS credentials |
| `AWS_REGION` | Defaults to `us-west-2` |
| `DATA_MODE` | `auto` \| `local` \| `live` \| `demo` |
| `S3_RAW_BUCKET` / `S3_ATHENA_RESULTS` | Override default bucket names |
