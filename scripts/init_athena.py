import boto3
import sys

def init_athena_environment():
    region = boto3.session.Session().region_name or 'us-west-2'
    s3_client = boto3.client('s3')
    glue_client = boto3.client('glue')
    
    # 1. Create S3 Bucket for Athena query results
    athena_bucket = 'nba-dashboard-athena-results-jhk'
    try:
        s3_client.head_bucket(Bucket=athena_bucket)
        print(f"Bucket {athena_bucket} already exists.")
    except:
        print(f"Creating Athena results bucket: {athena_bucket} in {region}...")
        try:
            if region != 'us-east-1':
                s3_client.create_bucket(Bucket=athena_bucket, CreateBucketConfiguration={'LocationConstraint': region})
            else:
                s3_client.create_bucket(Bucket=athena_bucket)
            print("Successfully created Athena results bucket.")
        except Exception as e:
            print(f"Error creating Athena results bucket: {e}")
            sys.exit(1)
            
    # 2. Create AWS Glue Database for our dbt models
    database_name = 'nba_dashboard_db'
    try:
        glue_client.get_database(Name=database_name)
        print(f"Glue Database '{database_name}' already exists.")
    except glue_client.exceptions.EntityNotFoundException:
        print(f"Creating Glue Database '{database_name}'...")
        try:
            glue_client.create_database(
                DatabaseInput={
                    'Name': database_name,
                    'Description': 'Database for NBA Betting Intelligence Dashboard'
                }
            )
            print("Successfully created Glue Database.")
        except Exception as e:
            print(f"Error creating Glue Database: {e}")
            sys.exit(1)
            
if __name__ == "__main__":
    init_athena_environment()
