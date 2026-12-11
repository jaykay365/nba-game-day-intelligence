# CLAUDE.md

## Commands
```bash
# Call any agent tool by hand (no credentials needed in demo mode)
DATA_MODE=demo python -m agent.tools get_slate
DATA_MODE=demo python -m agent.tools get_game_prediction '{"game_id": "002260900"}'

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

Unit tests live in `tests/` (model math, data joins, tool contracts, config mappings, demo schema parity); CI runs them before the pipeline. Dependencies are in `.venv` (primary) or `venv`.

## Architecture
The pipeline is a linear ELT chain feeding an LLM analyst agent:

```
ESPN / The Odds API
    → scripts/scrape_*.py       (raw CSVs to data/raw/)
    → scripts/upload_to_s3.py   (raw CSVs → S3 raw zone)
    → dbt (Athena)              (stg_* views → marts_daily_slate table)
    → agent/data.py             (load_slate: one enriched dict per game)
    → agent/tools.py            (typed tools the LLM calls)
```

**Data mode** (`DATA_MODE` env var, default `auto`) controls what `agent/data.py` reads:
- `demo` — always use `data_demo.py` synthetic slate (seeded by date, reproducible); no credentials needed
- `local` — read that date's `data/raw/*.csv` directly
- `live` — query Athena for `marts_daily_slate`
- `auto` — try local → Athena → demo in order

`load_slate(date)` in `agent/data.py` handles this routing, caches per (date, mode) for 5 minutes, and returns `(games, source)`. Tools put `source` in every result.

## Key design decisions

**Two data shapes flow into the agent.** Local/demo mode returns a `dict` of four DataFrames (`games`, `odds`, `injuries`, `form`) that `enrich()` joins in Python. Athena/live mode returns a single pre-joined DataFrame (`marts_daily_slate`), which carries injury counts but not player lists.

**Column name duality.** The raw ESPN CSV uses uppercase column names (`HOME_TEAM`, `VISITOR_TEAM_ID`, `GAME_STATUS_TEXT`). The demo generator and the Athena mart use lowercase (`home_abbr`, `away_team_id`, `game_status`). `enrich()` detects which convention is present.

**NaN discipline.** Empty CSV cells come back from pandas as NaN; `str(NaN)` is the truthy string `"nan"` and `dict.get(k, default)` passes a present NaN straight through. Read values with `num()`, `text()` and `_or()` from `agent/data.py`, never raw.

**Tools** (`agent/tools.py`): each is a function taking a Pydantic args model and returning a Pydantic result subclassing `ToolResult` (`source`, `as_of`). The API's JSON schema is generated from the args model, and the docstring is the description the LLM reads. Tools raise `ValueError` with a message that names valid input, so the model can correct its next call. Stake sizing (Kelly) is deliberately not exposed: analytics, not betting advice.

**Win probability model** (`models/win_probability.py`): pure NumPy, no sklearn. Blends spread (65%) and vig-removed moneyline (35%), then adds a form+injury differential capped at ±10 pp and a rest/back-to-back differential (±1.5 pp). Flags an "edge" when model diverges from the spread-implied probability by ≥3 pp, and converts edges to expected value per $100. `models/backtest.py` validates the non-market signal against real completed games and writes `data/backtest_*.csv`, which `get_model_calibration` and `get_team_backtest_record` read (recomputing metrics from per-game rows, not the pre-rounded summary).

**Schema evolution is append-only.** The Glue raw tables map CSV columns positionally (OpenCSVSerde), so new scraper fields (`SEASON_TYPE`, `GAME_NOTE`, `SERIES_SUMMARY`, `HOME_SCORE`, `AWAY_SCORE` on games; `rest_days` on form) are always appended at the end of the CSV. Adding a column mid-row would silently shift every column after it. After adding columns, re-run `python scripts/init_athena.py` once to refresh the DDL.

**Playoff metadata is data, never hardcoded.** `get_game_notes` reads the scraped `game_note`/`series_summary` fields (ESPN provides these). ESPN uses short codes (NY, GS, SA, NO, UTAH, WSH) in abbreviations and series summaries; `normalize_series()` in `agent/data.py` maps them.

**Team identity** is always the 3-letter abbreviation. `config.py` is the single source of truth: `ESPN_SHORT_TO_ABBR` (used by the scraper and the backtest file reader) plus reverse-lookup dicts (`TEAM_ABBR_TO_NAME`, `TEAM_ABBR_TO_ID`, `TEAM_ALIAS_TO_ABBR`). `resolve_team_abbr()` is case-insensitive and accepts names, cities, nicknames and ESPN codes.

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
