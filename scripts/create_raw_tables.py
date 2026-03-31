import boto3
import time

def run_athena_query(query, database, result_bucket):
    client = boto3.client('athena', region_name='us-west-2')
    response = client.start_query_execution(
        QueryString=query,
        QueryExecutionContext={'Database': database},
        ResultConfiguration={'OutputLocation': f's3://{result_bucket}/athena-logs/'}
    )
    query_id = response['QueryExecutionId']
    
    while True:
        status = client.get_query_execution(QueryExecutionId=query_id)
        state = status['QueryExecution']['Status']['State']
        if state in ['SUCCEEDED', 'FAILED', 'CANCELLED']:
            break
        time.sleep(1)
        
    if state != 'SUCCEEDED':
        reason = status['QueryExecution']['Status']['StateChangeReason']
        print(f"Query Failed: {reason}")
    else:
        print(f"Query Succeeded.")

def create_raw_tables():
    db = 'nba_dashboard_db'
    bucket = 'nba-dashboard-athena-results-jhk'
    raw_bucket = 'nba-dashboard-raw-data-jhk'
    
    print("Creating raw_games table...")
    q_games = f"""
    CREATE EXTERNAL TABLE IF NOT EXISTS {db}.raw_games (
        GAME_DATE_EST string,
        GAME_ID string,
        GAME_STATUS_TEXT string,
        HOME_TEAM_ID string,
        VISITOR_TEAM_ID string,
        HOME_TEAM string,
        AWAY_TEAM string
    )
    ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
    STORED AS TEXTFILE
    LOCATION 's3://{raw_bucket}/raw/nba/'
    TBLPROPERTIES ('skip.header.line.count'='1');
    """
    run_athena_query(q_games, db, bucket)

    print("Creating raw_odds table...")
    q_odds = f"""
    CREATE EXTERNAL TABLE IF NOT EXISTS {db}.raw_odds (
        game_id_txt string,
        commence_time string,
        home_team string,
        away_team string,
        bookmaker string,
        ml_home string,
        ml_away string,
        spread_home string,
        spread_away string,
        total_over string,
        total_under string,
        scrape_timestamp string
    )
    ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
    STORED AS TEXTFILE
    LOCATION 's3://{raw_bucket}/raw/odds/'
    TBLPROPERTIES ('skip.header.line.count'='1');
    """
    run_athena_query(q_odds, db, bucket)

    print("Creating raw_injuries table...")
    q_inj = f"""
    CREATE EXTERNAL TABLE IF NOT EXISTS {db}.raw_injuries (
        Team string,
        Player string,
        Position string,
        Updated string,
        Status string,
        scrape_date string
    )
    ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
    STORED AS TEXTFILE
    LOCATION 's3://{raw_bucket}/raw/injuries/'
    TBLPROPERTIES ('skip.header.line.count'='1');
    """
    run_athena_query(q_inj, db, bucket)

if __name__ == "__main__":
    create_raw_tables()
