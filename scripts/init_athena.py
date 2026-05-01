"""
One-time AWS setup for the NBA Game Day Intelligence data lake.

Creates and configures everything dbt needs to run against Athena:

  1. S3 buckets — raw data + Athena query results
  2. Glue database — `nba_dashboard_db`
  3. Glue catalog tables — raw_games, raw_odds, raw_injuries, raw_form
     (each pointing at its corresponding S3 prefix)

Idempotent
"""
import os
import sys
import time
import logging

import boto3
from botocore.exceptions import ClientError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import AWS_REGION, S3_RAW_BUCKET, S3_ATHENA_RESULTS, GLUE_DATABASE

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# S3 — buckets
# ---------------------------------------------------------------------------
def ensure_bucket(s3, name: str, region: str) -> None:
    try:
        s3.head_bucket(Bucket=name)
        log.info("✓ Bucket exists: %s", name)
        return
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
            raise   # auth error, etc.

    log.info("Creating bucket: %s (region=%s)", name, region)
    create_kwargs = {"Bucket": name}
    if region != "us-east-1":
        create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": region}
    s3.create_bucket(**create_kwargs)
    log.info("✓ Created bucket: %s", name)


# ---------------------------------------------------------------------------
# Glue — database
# ---------------------------------------------------------------------------
def ensure_database(glue, name: str) -> None:
    try:
        glue.get_database(Name=name)
        log.info("✓ Glue database exists: %s", name)
        return
    except glue.exceptions.EntityNotFoundException:
        pass

    glue.create_database(DatabaseInput={
        "Name": name,
        "Description": "NBA Game Day Intelligence — raw + transformed data lake",
    })
    log.info("✓ Created Glue database: %s", name)


# ---------------------------------------------------------------------------
# Athena — DDL execution
# ---------------------------------------------------------------------------
def run_athena(athena, sql: str, db: str, output_loc: str, label: str) -> None:
    log.info("Running: %s", label)
    resp = athena.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": db},
        ResultConfiguration={"OutputLocation": output_loc},
    )
    qid = resp["QueryExecutionId"]
    while True:
        status = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        state = status["State"]
        if state == "SUCCEEDED":
            log.info("  ✓ %s", label)
            return
        if state in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"{label} failed: {status.get('StateChangeReason', 'unknown')}")
        time.sleep(1)


# ---------------------------------------------------------------------------
# Table DDL — column order MUST match the CSV files written by the scrapers
# ---------------------------------------------------------------------------
def _csv_serde(raw_bucket: str, prefix: str) -> str:
    """Common SerDe block for CSV-backed external tables."""
    return f"""
    ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
    WITH SERDEPROPERTIES (
        'separatorChar' = ',',
        'quoteChar'     = '"',
        'escapeChar'    = '\\\\'
    )
    STORED AS TEXTFILE
    LOCATION 's3://{raw_bucket}/raw/{prefix}/'
    TBLPROPERTIES ('skip.header.line.count' = '1')
    """


# Table → (s3 prefix, column DDL).  Order must match the CSV header.
TABLE_DEFS = {
    # scrape_games.py output
    "raw_games": ("games", """
        game_date_est    string,
        game_id          string,
        game_status_text string,
        home_team_id     string,
        visitor_team_id  string,
        home_team        string,
        away_team        string
    """),

    # scrape_odds.py output
    "raw_odds": ("odds", """
        game_id_txt      string,
        commence_time    string,
        home_team        string,
        away_team        string,
        bookmaker        string,
        ml_home          string,
        ml_away          string,
        spread_home      string,
        spread_away      string,
        total_over       string,
        total_under      string,
        scrape_timestamp string
    """),

    # scrape_injuries.py (ESPN format) output
    "raw_injuries": ("injuries", """
        team_abbr   string,
        player      string,
        position    string,
        status      string,
        injury      string,
        updated     string,
        scrape_date string
    """),

    # scrape_games.py form-stats output
    "raw_form": ("form", """
        team_id            string,
        last_5_w           string,
        last_5_l           string,
        last_5_pts_for     string,
        last_5_pts_against string,
        last_5_net_rtg     string,
        date               string
    """),
}


def create_raw_tables(athena, db: str, raw_bucket: str, results_bucket: str) -> None:
    output_loc = f"s3://{results_bucket}/setup/"
    for table_name, (s3_prefix, columns) in TABLE_DEFS.items():
        # DROP first so we always produce the latest schema. EXTERNAL tables
        # only drop the metadata, not the underlying CSV files in S3.
        run_athena(
            athena,
            f"DROP TABLE IF EXISTS {db}.{table_name}",
            db, output_loc,
            f"DROP {table_name}",
        )
        run_athena(
            athena,
            f"CREATE EXTERNAL TABLE {db}.{table_name} (\n"
            f"  {columns.strip()}\n"
            f"){_csv_serde(raw_bucket, s3_prefix)};",
            db, output_loc,
            f"CREATE {table_name}",
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    log.info("=" * 64)
    log.info(" NBA Game Day Intelligence — AWS setup")
    log.info("=" * 64)
    log.info("  Region:         %s", AWS_REGION)
    log.info("  Raw bucket:     %s", S3_RAW_BUCKET)
    log.info("  Athena results: %s", S3_ATHENA_RESULTS)
    log.info("  Glue database:  %s", GLUE_DATABASE)
    log.info("=" * 64)

    s3     = boto3.client("s3",     region_name=AWS_REGION)
    glue   = boto3.client("glue",   region_name=AWS_REGION)
    athena = boto3.client("athena", region_name=AWS_REGION)

    log.info("[1/3] Ensuring S3 buckets...")
    ensure_bucket(s3, S3_RAW_BUCKET,     AWS_REGION)
    ensure_bucket(s3, S3_ATHENA_RESULTS, AWS_REGION)

    log.info("[2/3] Ensuring Glue database...")
    ensure_database(glue, GLUE_DATABASE)

    log.info("[3/3] (Re)creating Glue catalog tables...")
    create_raw_tables(athena, GLUE_DATABASE, S3_RAW_BUCKET, S3_ATHENA_RESULTS)

    log.info("=" * 64)
    log.info(" ✓ Setup complete. The daily pipeline can now run dbt successfully.")
    log.info("=" * 64)


if __name__ == "__main__":
    main()
