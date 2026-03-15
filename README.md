# NBA Betting Intelligence Dashboard

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![AWS](https://img.shields.io/badge/AWS-S3%20%7C%20Athena%20%7C%20Glue-orange.svg)](https://aws.amazon.com/)
[![dbt](https://img.shields.io/badge/dbt-Data%20Build%20Tool-FF69B4.svg)](https://www.getdbt.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B.svg)](https://streamlit.io/)
[![ETL](https://img.shields.io/badge/Pipeline-GitHub%20Actions-green.svg)](https://github.com/features/actions)

An end-to-end, automated data pipeline and interactive decision-support dashboard for NBA betting. 

This project aggregates daily NBA matchups, team form metrics, real-time betting odds, and injury reports to provide a centralized hub for pre-game research. **Note:** This tool provides data-driven situational insights, not explicit gambling advice or picks.

---

## 🎯 Project Objectives

As a Data Scientist/Data Engineer, I built this project to demonstrate proficiency in:
*   **Data Engineering & ETL:** Building automated Python pipelines to scrape and ingest messy web data and API responses.
*   **Cloud Architecture:** Utilizing AWS (S3, Athena, Glue) for scalable data storage and serverless querying.
*   **Analytics Engineering:** Utilizing **dbt (data build tool)** to create modular, tested, and documented SQL data models.
*   **Data Product Development:** Designing and deploying a fast, interactive **Streamlit** application that translates raw query results into actionable visual insights for the end user.
*   **CI/CD Automation:** Orchestrating daily data refreshes and transformations using **GitHub Actions**.

## 🏗️ High-Level Architecture

The project follows a modern ELT (Extract, Load, Transform) paradigm:

1. **Ingest (Extract):** Scheduled Python scripts fetch daily schedule/form (`nba_api`), scrape injury reports (BeautifulSoup), and request betting lines (The Odds API).
2. **Store (Load):** Raw JSON and CSV data are loaded into an **AWS S3** bucket (Data Lake).
3. **Transform (dbt & AWS Athena):** 
   * **AWS Glue** crawls the raw S3 bucket to create an external table catalog.
   * **dbt** executes SQL models via **AWS Athena** to clean, join, and aggregate the raw data into a dimensional model (e.g., `daily_slate` table).
   * Cleaned Parquet files are written back to a curated S3 bucket.
4. **Serve & Visualize:** A **Streamlit** dashboard reads the curated Parquet files directly from S3, rendering interactive matchup cards, odds comparisons, and team trend visualizations.

*(Insert Architecture Diagram Here)*

## 🗄️ Data Model (V1)

The dbt project transforms raw data into the following core analytic tables:
*   `stg_games`: Game dates, times, and participating teams.
*   `stg_odds`: Moneyline, spread, and total points with timestamps.
*   `stg_injuries`: Player availability status (out/questionable/probable).
*   `fct_team_form`: Rolling 5-game performance features (win %, net rating, avg points for/against).
*   **`marts_daily_slate`**: The core denormalized table joining the above features, powering the Streamlit frontend.

## 🚀 Fast Forward: Running Locally

If you'd like to run the ingestion scripts locally:

1. Clone the repository: `git clone https://github.com/jaykay365/nba-game-day-intelligence.git`
2. Create and activate a virtual environment: `python -m venv venv && source venv/bin/activate`
3. Install dependencies: `pip install -r requirements.txt`
4. Set your environment variables in a `.env` file (e.g., `ODDS_API_KEY`).
5. Run the web scrapers:
   ```bash
   python scripts/scrape_games.py
   python scripts/scrape_injuries.py
   python scripts/scrape_odds.py
   ```

## 📬 Contact & Portfolio
*   **Author**: Junghoon Kim (junghoon_kim98@berkeley.edu)
*   **LinkedIn**: [Your LinkedIn URL Here]
