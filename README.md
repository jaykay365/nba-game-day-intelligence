# NBA Game Day Intelligence

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B.svg?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![dbt](https://img.shields.io/badge/dbt-Transforms-FF694B.svg?logo=dbt&logoColor=white)](https://www.getdbt.com/)
[![AWS](https://img.shields.io/badge/AWS-S3%20%7C%20Glue%20%7C%20Athena-232F3E.svg?logo=amazonaws&logoColor=white)](https://aws.amazon.com/)
[![GitHub Actions](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF.svg?logo=githubactions&logoColor=white)](https://github.com/features/actions)

A daily ELT pipeline that pulls NBA games, betting odds, injuries, and recent
form, transforms them in dbt, and serves the result through a Streamlit
dashboard with a logistic-regression win-probability model on top of the
spread.

Built end-to-end on AWS (S3 + Glue + Athena), orchestrated by GitHub Actions.

## What's in the repo

```
nba-game-day-intelligence/
  app.py                 Streamlit dashboard
  config.py              Team mappings, AWS resource names, data mode toggle
  data_demo.py           Synthetic data so the app runs without credentials
  models/
    win_probability.py   Spread-blend model with form and injury adjustments
  scripts/
    scrape_games.py      Games + last-5 form (ESPN scoreboard API)
    scrape_odds.py       Spreads, totals, moneylines (The Odds API)
    scrape_injuries.py   League-wide injuries (ESPN)
    upload_to_s3.py      Push CSVs to the raw zone
    run_pipeline.py      Run all of the above locally end-to-end
    init_athena.py       One-time AWS setup (buckets, glue db, tables)
  nba_dbt/
    models/staging/      stg_games, stg_odds, stg_injuries, stg_form
    models/marts/        marts_daily_slate
    dbt_project.yml
    profiles.yml
  .github/workflows/
    daily_pipeline.yml   11 AM ET cron + manual trigger
    setup_athena.yml     Manual AWS setup
```

## Architecture

```
ESPN / The Odds API
        |
        v  (Python scrapers)
   data/raw/*.csv
        |
        v  (upload_to_s3.py)
   S3 raw zone  ----> Glue catalog (raw_games, raw_odds, raw_injuries, raw_form)
        |
        v  (dbt run against Athena)
   stg_*  -->  marts_daily_slate
        |
        v  (Streamlit reads via boto3, or local CSVs in dev)
   Dashboard
```

## Quick start

The dashboard runs without AWS or API keys via a synthetic demo slate:

```bash
git clone https://github.com/jaykay365/nba-game-day-intelligence.git
cd nba-game-day-intelligence
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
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

The dashboard reads `marts_daily_slate` in live mode, or local CSVs in dev
mode (set via `DATA_MODE` in `.env`).

## Win probability model

The model produces a home-team win probability by blending three signals:

| Signal | Weight | Source |
|--------|--------|--------|
| Spread (logistic) | 65% | DraftKings spread |
| Moneyline implied | 35% | DraftKings ML, vig removed |
| Form + injuries adj | +/- 10% | last-5 net rating delta, players out |

```
P(home) = sigma(-0.16 * away_spread)  ->  blended with implied prob from ML
                                       ->  +/- form_adj(home, away, injuries)
```

When the adjusted probability diverges from the raw market implied probability
by more than 3 points, the dashboard flags the game as having a model-vs-market
edge.

## Notes on data sources

- Games and form: ESPN scoreboard API. No key required, fast, reliable.
- Odds: The Odds API free tier (500 requests / month, plenty for one daily run).
- Injuries: ESPN's league-wide injuries endpoint. One call returns all teams.

## Contact

Junghoon Kim
[junghoon_kim98@berkeley.edu](mailto:junghoon_kim98@berkeley.edu) ·
[LinkedIn](https://www.linkedin.com/in/junghoon-kim-07809b217/) ·
[GitHub](https://github.com/jaykay365)
