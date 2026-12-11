# NBA Game Day Intelligence

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![dbt](https://img.shields.io/badge/dbt-Transforms-FF694B.svg?logo=dbt&logoColor=white)](https://www.getdbt.com/)
[![AWS](https://img.shields.io/badge/AWS-S3%20%7C%20Glue%20%7C%20Athena-232F3E.svg?logo=amazonaws&logoColor=white)](https://aws.amazon.com/)
[![GitHub Actions](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF.svg?logo=githubactions&logoColor=white)](https://github.com/features/actions)

A grounded LLM analyst for the NBA slate, built on a daily ELT pipeline that
pulls games, betting odds, injuries, and recent form, transforms them in dbt,
and runs a backtested win-probability model on top.

**Status:** being rebuilt agent-first. The typed tool layer the agent calls
(`agent/tools.py`) is done; the tool-use loop, grounding check, eval harness,
and chat UI are next.

Built end-to-end on AWS (S3 + Glue + Athena), orchestrated by GitHub Actions,
gated by a unit test suite.

## What's in the repo

```
nba-game-day-intelligence/
  agent/
    data.py              Loads one day's slate (Athena / local CSV / demo),
                         joins odds, form, injuries, attaches model output
    tools.py             Typed tools the LLM calls; Pydantic args + results
  config.py              Team mappings, AWS resource names, data mode toggle
  data_demo.py           Synthetic slate, schema-identical to pipeline output
  models/
    win_probability.py   Spread/ML blend + form, injury, and rest adjustments,
                         expected value and fractional-Kelly staking helpers
    backtest.py          Validates the form+rest signal on real completed games
  scripts/
    scrape_games.py      Games, series metadata + last-5 form (ESPN scoreboard)
    scrape_odds.py       Spreads, totals, moneylines (The Odds API)
    scrape_injuries.py   League-wide injuries (ESPN)
    upload_to_s3.py      Push CSVs to the raw zone
    run_pipeline.py      Run all of the above locally end-to-end
    init_athena.py       One-time AWS setup (buckets, glue db, tables)
  tests/                 Model math, data joins, tools, config, demo parity
  nba_dbt/
    models/staging/      stg_games, stg_odds, stg_injuries, stg_form
    models/marts/        marts_daily_slate
    dbt_project.yml
    profiles.yml
  .github/workflows/
    daily_pipeline.yml   tests + 11 AM ET cron + manual trigger
    setup_athena.yml     Manual AWS setup
```

## Architecture

```mermaid
flowchart LR
    A[ESPN scoreboard API] --> S1[scrape_games.py]
    B[The Odds API] --> S2[scrape_odds.py]
    C[ESPN injuries API] --> S3[scrape_injuries.py]
    S1 & S2 & S3 --> R[data/raw/*.csv]
    R --> U[upload_to_s3.py] --> S3R[(S3 raw zone)]
    S3R --> G[Glue catalog] --> DBT[dbt: stg_* views -> marts_daily_slate]
    DBT --> ATH[(Athena)]
    ATH --> AD[agent/data.py]
    R -. local dev mode .-> AD
    M[win_probability.py] --> AD
    AD --> T[agent/tools.py]
    BT[backtest.py] -. calibration .-> T
```

The data layer degrades gracefully: live Athena data, then local pipeline
CSVs, then a synthetic demo slate (seeded by date, so it is reproducible) that
mirrors the pipeline's schemas. Every tool result carries a `source` field, so
an answer built on demo data says so.

## Quick start

The tools run without AWS or API keys on the synthetic demo slate:

```bash
git clone https://github.com/jaykay365/nba-game-day-intelligence.git
cd nba-game-day-intelligence
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
DATA_MODE=demo python -m agent.tools get_slate
DATA_MODE=demo python -m agent.tools get_model_calibration
```

To run the real pipeline you need an AWS account, a free
[The Odds API](https://the-odds-api.com) key, and the following secrets either
in `.env` (locally) or as GitHub repo secrets (in CI):

- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `ODDS_API_KEY`

Then provision the data lake (one time):

```bash
python scripts/init_athena.py
```

And run the pipeline:

```bash
python scripts/run_pipeline.py
```

In CI, the `Daily NBA Data Pipeline` workflow does all three (scrape, upload,
dbt) on a daily cron at 11 AM ET. Trigger it manually from the Actions tab to
test.

## Data model

Four raw CSV tables in S3, three transformations:

| Layer | Models | Materialization | Notes |
|-------|--------|-----------------|-------|
| Raw | `raw_games`, `raw_odds`, `raw_injuries`, `raw_form` | Glue external tables | CSV in S3, schema-on-read via OpenCSVSerde |
| Staging | `stg_games`, `stg_odds`, `stg_injuries`, `stg_form` | View | Cast types, normalize team codes, drop bad rows |
| Mart | `marts_daily_slate` | Table | One row per game with the latest odds, form, and injury counts |

The agent's data layer reads `marts_daily_slate` in live mode, or local CSVs
in dev mode (set via `DATA_MODE` in `.env`).

## Win probability model

The model produces a home-team win probability by blending four signals:

| Signal | Weight | Source |
|--------|--------|--------|
| Spread (logistic) | 65% | DraftKings spread |
| Moneyline implied | 35% | DraftKings ML, vig removed |
| Form + injuries adj | +/- 10% | last-5 net rating delta, players out |
| Rest / back-to-back | +/- 1.5% | days since each team's last game |

```
P(home) = sigma(-0.16 * away_spread)  ->  blended with implied prob from ML
                                       ->  +/- form_adj(home, away, injuries)
                                       ->  +/- rest_adj(home, away)
```

When the adjusted probability diverges from the spread-implied probability by
3+ points, the model flags an edge and prices it as expected value per $100 at
the posted moneyline. That is reported as a calculation, not a recommendation:
the agent's tools deliberately do not expose stake sizing.

## Model validation

`models/backtest.py` replays the season chronologically and scores the
non-market signal (last-5 form + home court + rest) against every completed
game, with no lookahead. Latest run, 200-day window:

| Metric | Value |
|--------|-------|
| Games scored | 1,031 |
| Model accuracy | **62.9%** |
| Always-pick-home baseline | 55.3% |
| Pick-better-net-rating baseline | 62.1% |
| Brier score | 0.2271 (0.25 = coin flip) |

Calibration is checked per probability bucket — games the model calls at
60-70% should land near 65%. The first backtest exposed a miscalibration:
the classic ~3 point home-court advantage was too strong for the 2025-26
season (league home win rate ran ~55%), making every bucket overconfident
toward the home side. A grid search over the home-court and net-rating
coefficients (scored on Brier) recalibrated it; buckets now track actuals
within a few points. Run it yourself:

```bash
python models/backtest.py --days 200        # score + calibration table
python models/backtest.py --days 200 --fit  # parameter grid search
```

The agent reads these results through `get_model_calibration`, which
recomputes every metric from the per-game rows and states the backtest's
scope (non-market signal only) alongside the numbers.

## Tests

```bash
pytest -q   # model math, data joins, tool contracts, config mappings, demo parity
```

CI runs the suite before the pipeline: if model math or team mappings break,
nothing ships downstream.

## Notes on data sources

- Games and form: ESPN scoreboard API. No key required, fast, reliable.
- Odds: The Odds API free tier (500 requests / month, plenty for one daily run).
- Injuries: ESPN's league-wide injuries endpoint. One call returns all teams.

## Contact

Junghoon Kim
[junghoon_kim98@berkeley.edu](mailto:junghoon_kim98@berkeley.edu) ·
[LinkedIn](https://www.linkedin.com/in/junghoon-kim-07809b217/) ·
[GitHub](https://github.com/jaykay365)
