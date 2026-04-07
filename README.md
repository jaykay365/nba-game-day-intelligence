<div align="center">
  
# 🏀 NBA Game Day Intelligence Platform

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![AWS](https://img.shields.io/badge/AWS-S3%20%7C%20Athena%20%7C%20Glue-232F3E.svg?logo=amazon-aws)](https://aws.amazon.com/)
[![dbt](https://img.shields.io/badge/dbt-Data%20Build%20Tool-FF69B4.svg)](https://www.getdbt.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B.svg)](https://streamlit.io/)
[![ETL/Orchestration](https://img.shields.io/badge/Pipeline-GitHub%20Actions-2088FF.svg?logo=github-actions)](https://github.com/features/actions)

An automated, end-to-end data pipeline and interactive decision-support dashboard for daily NBA betting.

</div>

---

## 🎯 Project Overview & Business Value

This project provides a centralized intelligence hub for pre-game NBA research by aggregating daily matchups, real-time betting odds, injury reports, and long-term team form metrics. 

As a **Data Engineer and Analytics Professional**, I built this end-to-end data product to demonstrate my ability to:
- **Build resilient ETL/ELT pipelines** to extract dirty, inconsistent data from disparate APIs and websites.
- **Design decoupled Cloud infrastructure** on AWS using serverless services (S3, Athena, Glue) for scalable, cost-effective data warehousing.
- **Implement Analytics Engineering best practices** using **dbt (data build tool)** for modular, tested, and documented SQL transformation.
- **Deliver actionable business intelligence** via a low-latency, dynamic frontend UI that democratizes the underlying data.

---

## 📸 Product Demo

![NBA Dashboard Demo](assets/demo.png)

*The frontend application querying the AWS Athena analytics catalog in real-time, providing an at-a-glance view of daily NBA games, current betting lines, and critical injury reports.*

---

## 🏗️ System Architecture

The ecosystem embraces a modern **ELT (Extract, Load, Transform)** paradigm, decoupling data ingestion from downstream analytical processing.

```mermaid
graph LR
    subgraph Data Sources
        A[🏀 nba_api<br>Schedule/Form]
        B[🏥 Web Scraping<br>Injury Reports]
        C[📈 The Odds API<br>Betting Lines]
    end

    subgraph AWS Data Lake & Processing
        D[(S3 Raw Bucket<br>JSON/CSV)]
        E{AWS Glue<br>Data Catalog}
        F((AWS Athena<br>Serverless SQL))
        
        G[dbt Core<br>Transformation Layer]
        H[(S3 Curated Bucket<br>Parquet)]
    end

    subgraph Presentation View
        I[💻 Streamlit UI<br>Decision Support]
        J[🤖 ML Win Probability<br>(Alpha Features)]
    end

    A -- Python Scripts --> D
    B -- Python Scripts --> D
    C -- Python Scripts --> D
    
    D --> E
    E --> F
    F <--> G
    G -- "Creates Dimensional Models" --> H
    H --> I
    H --> J

    classDef aws fill:#FF9900,stroke:#232F3E,stroke-width:2px,color:black
    classDef tools fill:#f9f6f6,stroke:#333,stroke-width:2px,color:black
    class D,E,F,H aws
    class A,B,C,G,I tools
```

## 🛠️ Core Technologies

*   **Ingestion & Scraping:** Python 3, `requests`, `BeautifulSoup4`, `pandas`
*   **Data Lake / Storage:** Amazon S3 (Raw / Curated Tiers)
*   **Serverless Query Engine:** Amazon Athena, AWS Glue Data Catalog
*   **Data Transformation:** dbt Core (SQL modeling, documentation, data testing)
*   **Data Visualization & Data Science:** Streamlit, Pandas (Including a robust Offline Demonstration Mode & ML Win Probabilities).
*   **Automation:** Planned GitHub Actions for daily ELT orchestration

---

## 🗄️ Dimensional Data Modeling

The raw JSON/CSV dumps are transformed into a clean dimensional model serving the application layer. Data quality and lineage are tracked within the associated `dbt` project.

- **Staging Layer (`stg_games`, `stg_odds`, `stg_injuries`)**: Type casting, basic string cleansing, standardizing timestamps.
- **Fact / Intermediate Layers (`fct_team_form`)**: Aggregated metrics combining rolling historical performance (e.g., last 5 games net rating, pace, offensive rating).
- **Mart Layer (`marts_daily_slate`)**: The core, denormalized presentation table dynamically queried by the Streamlit application to ensure sub-second UI load times.

---

## 💡 Key Challenges & Solutions

1. **Schema Evolution & Changing APIs**: 
   * *Problem*: Inconsistent data schemas from web scraping HTML tables natively subject to change. 
   * *Solution*: Implemented defensive python parsing logic and relegated strict type enforcement to the `dbt` models, ensuring downstream pipelines fail gracefully when upstream schemas drift.
2. **Serverless Big Data Integration**:
   * *Problem*: Loading data into dashboards cleanly using cloud-native tools without excessive fixed infrastructure costs.
   * *Solution*: Utilized `boto3` to interface directly with AWS Athena. Built a polling mechanism inside the Python application layer to retrieve asynchronous Athena query results seamlessly from S3.
3. **Optimized Latency**:
   * *Problem*: Athena queries can take seconds to initialize, frustrating end users.
   * *Solution*: Stored final dbt artifacts as compressed `Parquet` files instead of native CSVs and implemented Streamlit's `@st.cache_data` decorators with intelligent TTLs (Time to Live) to prevent redundant AWS billing and deliver instant dashboard re-loads.

---

## 🚀 Fast Forward: Running Locally

Want to inspect the Python application or run the data pipeline locally?

1. **Clone the repository:** 
   ```bash
   git clone https://github.com/jaykay365/nba-game-day-intelligence.git
   cd NBA_Predictor
   ```
2. **Setup your environment:** 
   ```bash
   python3 -m venv venv 
   source venv/bin/activate
   pip install -r requirements.txt
   ```
3. **Configure Secrets:** 
   * Create a `.env` file referencing your `ODDS_API_KEY` and any necessary AWS credentials (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`).
4. **Trigger the Data Ingestion Pipeline:**
   ```bash
   python scripts/scrape_games.py
   python scripts/scrape_injuries.py
   python scripts/scrape_odds.py
   ```
5. **Launch the Dashboard:**
   ```bash
   streamlit run app.py
   ```

---

## 📬 Contact & Portfolio
*   **Author**: Junghoon Kim
*   **Email**: [junghoon_kim98@berkeley.edu](mailto:junghoon_kim98@berkeley.edu)
*   **LinkedIn**: [Junghoon Kim Profile](https://www.linkedin.com/in/junghoon-kim-07809b217/)

Thank you for visiting! Feel free to reach out with any questions about the data infrastructure or underlying codebase.
