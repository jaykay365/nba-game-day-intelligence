<div align="center">
  
# 🏀 NBA Game Day Intelligence Platform

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![AWS](https://img.shields.io/badge/AWS-S3%20%7C%20Athena%20%7C%20Glue-232F3E.svg?logo=amazon-aws)](https://aws.amazon.com/)
[![dbt](https://img.shields.io/badge/dbt-Data%20Build%20Tool-FF69B4.svg)](https://www.getdbt.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B.svg)](https://streamlit.io/)
[![Pipeline](https://img.shields.io/badge/Pipeline-GitHub%20Actions-2088FF.svg?logo=github-actions)](https://github.com/features/actions)

An automated, end-to-end **ELT data pipeline** and interactive **ML-powered decision-support dashboard** for daily NBA game analysis.

[Live Demo (Demo Mode)](#-quick-start) · [Architecture](#-system-architecture) · [Data Model](#-dimensional-data-modeling)

</div>

---

## 🎯 What This Project Demonstrates

This is a production-grade data engineering project that goes beyond a simple dashboard. It showcases:

| Skill Area | What I Built |
|---|---|
| **ETL/ELT Pipeline Design** | Python extraction scripts pulling from 3 disparate sources (API, web scraping, REST), loading to S3, transforming with dbt |
| **Cloud Data Infrastructure** | Serverless architecture on AWS (S3 data lake → Glue catalog → Athena query engine) — zero fixed infrastructure costs |
| **Analytics Engineering** | dbt project with staging/mart layers, schema documentation, data quality tests, and Parquet materialization |
| **Machine Learning** | Win probability model blending Vegas spreads, moneyline odds, team form, and injury data into calibrated predictions |
| **Data Visualization** | Multi-tab Streamlit dashboard with real-time analytics, betting edge detection, and interactive injury reports |
| **CI/CD & Automation** | GitHub Actions workflow for daily automated pipeline execution with job summaries |
| **Software Engineering** | Modular Python architecture, centralized config, proper logging, and a self-contained demo mode |

---

## 📸 Dashboard Preview

The dashboard runs in **Demo Mode** without any credentials — perfect for portfolio review:

![NBA Dashboard Demo](assets/demo.png)

**5 Interactive Tabs:**
- **Game Center** — At-a-glance matchup cards with ML win probability bars, live odds, and injury badges
- **Betting Analytics** — Market overview table, spread-vs-model comparison charts, automated edge detection
- **Injury Impact** — Expandable per-game injury reports with player-level detail and status badges
- **Team Form** — Last-5-game performance metrics, net rating comparisons, and efficiency stats
- **Model Details** — Full transparency into ML signal weights, per-game breakdowns, and confidence levels

---

## 🏗️ System Architecture

The platform follows a modern **ELT (Extract, Load, Transform)** paradigm, decoupling data ingestion from analytical processing:

```mermaid
graph LR
    subgraph "Extract (Python)"
        A[🏀 nba_api<br>Games & Form]
        B[🏥 CBS Sports<br>Injury Scraping]
        C[📈 The Odds API<br>Betting Lines]
    end

    subgraph "Load & Store (AWS)"
        D[(S3 Data Lake<br>Raw CSV)]
        E{AWS Glue<br>Data Catalog}
        F((Athena<br>Query Engine))
    end

    subgraph "Transform (dbt)"
        G[Staging Layer<br>Type casting, normalization]
        H[Mart Layer<br>Denormalized analytics]
    end

    subgraph "Serve & Predict"
        I[🤖 ML Model<br>Win Probability]
        J[💻 Streamlit<br>Dashboard]
    end

    A --> D
    B --> D
    C --> D
    D --> E --> F
    F --> G --> H
    H --> I --> J
    H --> J

    classDef aws fill:#FF9900,stroke:#232F3E,stroke-width:2px,color:black
    classDef ml fill:#9333ea,stroke:#7c3aed,stroke-width:2px,color:white
    class D,E,F aws
    class I ml
```

**Orchestrated daily via GitHub Actions** — the pipeline runs at 11 AM ET, ensuring fresh data before tip-off.

---

## 🤖 ML Win Probability Model

The model produces calibrated win probabilities by blending three signal layers:

| Signal | Weight | Source | Description |
|---|---|---|---|
| **Spread-Based** | 65% | Vegas lines | Logistic function calibrated on NBA spread-outcome history |
| **Moneyline Implied** | 35% | DraftKings | Vig-normalized implied probabilities |
| **Form + Injury Adj.** | ±10% | nba_api + CBS | Recent momentum, net rating, and roster health |

**Edge Detection**: When the model's adjusted probability diverges >3% from raw market implied probability, it flags the game as having a potential betting edge.

```
P(home_win) = σ(−0.16 × home_spread) + form_adj(home) − form_adj(away)

where form_adj = f(last5_record, net_rating, injuries)
```

---

## 🗄️ Dimensional Data Modeling

Raw JSON/CSV extracts are transformed into a clean dimensional model via **dbt Core**:

```
raw_games ──→ stg_games ──────────┐
raw_odds  ──→ stg_odds  ──────────┤
raw_injuries → stg_injuries ──────┤──→ marts_daily_slate
raw_form  ──→ stg_form  ──────────┘
```

| Layer | Models | Materialization | Purpose |
|---|---|---|---|
| **Staging** | `stg_games`, `stg_odds`, `stg_injuries`, `stg_form` | View | Type casting, team name normalization (abbreviation standardization), timestamp parsing |
| **Mart** | `marts_daily_slate` | Parquet Table | Denormalized game-level fact table joining odds, form, and injury aggregations |

All models include **schema documentation** and **data quality tests** (not_null, unique constraints).

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Extraction** | Python 3, `nba_api`, `requests`, `BeautifulSoup4` |
| **Storage** | Amazon S3 (raw CSV → curated Parquet) |
| **Catalog & Query** | AWS Glue Data Catalog, Amazon Athena |
| **Transformation** | dbt Core with `dbt-athena-community` adapter |
| **ML Prediction** | NumPy, logistic regression (custom implementation) |
| **Visualization** | Streamlit with custom CSS dark theme |
| **Automation** | GitHub Actions (daily cron schedule) |
| **Config** | `python-dotenv`, centralized `config.py` |

---

## 💡 Key Challenges & Solutions

### 1. Cross-Source Team Name Resolution
**Problem**: NBA API uses abbreviations (`LAL`), The Odds API uses full names (`Los Angeles Lakers`), CBS Sports uses city names (`Los Angeles`).  
**Solution**: Built a centralized team mapping in `config.py` and standardized all dbt staging models to 3-letter abbreviations, ensuring clean joins in the mart layer.

### 2. Serverless Query Latency
**Problem**: Athena queries take 2-5 seconds to initialize, frustrating dashboard users.  
**Solution**: Materialized the mart as compressed Parquet (not CSV), reducing scan size by ~80%. Combined with Streamlit's `@st.cache_data` with intelligent TTLs to eliminate redundant queries.

### 3. Portfolio Reviewability
**Problem**: Recruiters can't run the dashboard without AWS credentials and API keys.  
**Solution**: Built a self-contained **Demo Mode** with a statistically realistic data generator that produces games, odds, injuries, and form metrics modeled on actual NBA distributions. The dashboard is fully functional with zero configuration.

---

## 🚀 Quick Start

### Demo Mode (No credentials needed)
```bash
git clone https://github.com/jaykay365/nba-game-day-intelligence.git
cd nba-game-day-intelligence
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
The dashboard launches in **Demo Mode** automatically — no AWS or API keys required.

### Full Pipeline (With credentials)
```bash
# 1. Configure secrets
cp .env.example .env
# Edit .env with your ODDS_API_KEY and AWS credentials

# 2. Initialize AWS infrastructure
python scripts/init_athena.py
python scripts/create_raw_tables.py

# 3. Run the full ELT pipeline
python scripts/run_pipeline.py

# 4. Launch the dashboard
streamlit run app.py
```

---

## 📁 Project Structure

```
nba-game-day-intelligence/
├── app.py                    # Streamlit dashboard (5 tabs)
├── config.py                 # Centralized configuration & team mappings
├── data_demo.py              # Realistic demo data generator
├── models/
│   └── win_probability.py    # ML win probability model
├── scripts/
│   ├── run_pipeline.py       # Pipeline orchestrator
│   ├── scrape_games.py       # Extract: NBA API games + form
│   ├── scrape_odds.py        # Extract: The Odds API
│   ├── scrape_injuries.py    # Extract: CBS Sports scraper
│   └── upload_to_s3.py       # Load: S3 data lake ingestion
├── nba_dbt/
│   ├── models/
│   │   ├── staging/          # stg_games, stg_odds, stg_injuries, stg_form
│   │   └── marts/            # marts_daily_slate
│   ├── dbt_project.yml
│   └── profiles.yml
├── .github/
│   └── workflows/
│       └── daily_pipeline.yml  # Automated daily ELT
└── requirements.txt
```

---

## 📬 Contact

**Junghoon Kim** — Data Engineer & Analytics Professional  
[junghoon_kim98@berkeley.edu](mailto:junghoon_kim98@berkeley.edu) · [LinkedIn](https://www.linkedin.com/in/junghoon-kim-07809b217/) · [GitHub](https://github.com/jaykay365)
