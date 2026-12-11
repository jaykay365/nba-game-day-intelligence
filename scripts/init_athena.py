"""
One-time AWS setup for the data lake.

Creates the S3 buckets, Glue database, and 4 catalog tables that dbt needs
(raw_games, raw_odds, raw_injuries, raw_form). Safe to re-run; tables are
dropped and recreated so the schema stays in sync with the scrapers.

    python scripts/init_athena.py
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


def ensure_bucket(s3, name: str, region: str) -> None:
    try:
        s3.head_bucket(Bucket=name)
        log.info("bucket already exists: %s", name)
        return
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
            raise

    log.info("creating bucket %s in %s", name, region)
    create_kwargs = {"Bucket": name}
    if region != "us-east-1":
        create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": region}
    s3.create_bucket(**create_kwargs)
    log.info("created %s", name)


def ensure_database(glue, name: str) -> None:
    try:
        glue.get_database(Name=name)
        log.info("glue db already exists: %s", name)
        return
    except glue.exceptions.EntityNotFoundException:
        pass

    glue.create_database(DatabaseInput={
        "Name": name,
        "Description": "NBA dashboard data lake",
    })
    log.info("created glue db %s", name)


def run_athena(athena, sql: str, db: str, output_loc: str, label: str) -> None:
    log.info("%s", label)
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
            log.info("  done: %s", label)
            return
        if state in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"{label} failed: {status.get('StateChangeReason', 'unknown')}")
        time.sleep(1)


def _csv_serde(raw_bucket: str, prefix: str) -> str:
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


# table_name -> (s3 prefix, column DDL). column order must match the CSV header.
TABLE_DEFS = {
    "raw_games": ("games", """
        game_date_est    string,
        game_id          string,
        game_status_text string,
        home_team_id     string,
        visitor_team_id  string,
        home_team        string,
        away_team        string,
        season_type      string,
        game_note        string,
        series_summary   string,
        home_score       string,
        away_score       string
    """),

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

    "raw_injuries": ("injuries", """
        team_abbr   string,
        player      string,
        position    string,
        status      string,
        injury      string,
        updated     string,
        scrape_date string
    """),

    "raw_form": ("form", """
        team_id            string,
        last_5_w           string,
        last_5_l           string,
        last_5_pts_for     string,
        last_5_pts_against string,
        last_5_net_rtg     string,
        date               string,
        rest_days          string
    """),
}


def create_raw_tables(athena, db: str, raw_bucket: str, results_bucket: str) -> None:
    output_loc = f"s3://{results_bucket}/setup/"
    for table_name, (s3_prefix, columns) in TABLE_DEFS.items():
        # drop first; external tables only drop metadata, not the S3 data
        run_athena(
            athena,
            f"DROP TABLE IF EXISTS {db}.{table_name}",
            db, output_loc,
            f"drop {table_name}",
        )
        run_athena(
            athena,
            f"CREATE EXTERNAL TABLE {db}.{table_name} (\n"
            f"  {columns.strip()}\n"
            f"){_csv_serde(raw_bucket, s3_prefix)};",
            db, output_loc,
            f"create {table_name}",
        )


def main():
    log.info("AWS setup starting")
    log.info("  region:         %s", AWS_REGION)
    log.info("  raw bucket:     %s", S3_RAW_BUCKET)
    log.info("  athena results: %s", S3_ATHENA_RESULTS)
    log.info("  glue database:  %s", GLUE_DATABASE)

    s3     = boto3.client("s3",     region_name=AWS_REGION)
    glue   = boto3.client("glue",   region_name=AWS_REGION)
    athena = boto3.client("athena", region_name=AWS_REGION)

    log.info("step 1/3: s3 buckets")
    ensure_bucket(s3, S3_RAW_BUCKET,     AWS_REGION)
    ensure_bucket(s3, S3_ATHENA_RESULTS, AWS_REGION)

    log.info("step 2/3: glue database")
    ensure_database(glue, GLUE_DATABASE)

    log.info("step 3/3: glue tables")
    create_raw_tables(athena, GLUE_DATABASE, S3_RAW_BUCKET, S3_ATHENA_RESULTS)

    log.info("setup complete. dbt should now run cleanly.")


if __name__ == "__main__":
    main()
