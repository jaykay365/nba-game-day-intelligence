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

if __name__ == "__main__":
    db = 'nba_dashboard_db'
    bucket = 'nba-dashboard-athena-results-jhk'
    raw_bucket = 'nba-dashboard-raw-data-jhk'
    
    q_alter = f"ALTER TABLE {db}.raw_games SET LOCATION 's3://{raw_bucket}/raw/games/';"
    print("Fixing raw_games table location...")
    run_athena_query(q_alter, db, bucket)
