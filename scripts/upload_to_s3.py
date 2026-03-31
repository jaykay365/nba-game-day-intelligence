import os
import boto3
from datetime import datetime
import pytz
from botocore.exceptions import NoCredentialsError

def upload_to_s3(local_dir, bucket_name, s3_prefix=""):
    """
    Uploads all CSVs in local_dir to the specified S3 bucket.
    """
    s3_client = boto3.client('s3')
    
    # Check if bucket exists, if not, try to create it (might fail depending on permissions/globally unique name)
    try:
        s3_client.head_bucket(Bucket=bucket_name)
    except Exception as e:
        print(f"Bucket {bucket_name} not found or you don't have access. Attempting to create...")
        try:
            region = boto3.session.Session().region_name
            if region and region != 'us-east-1':
                s3_client.create_bucket(Bucket=bucket_name, CreateBucketConfiguration={'LocationConstraint': region})
            else:
                s3_client.create_bucket(Bucket=bucket_name)
            print(f"Created bucket {bucket_name}")
        except Exception as create_err:
            print(f"Failed to create bucket: {create_err}")
            return
    
    files_uploaded = 0
    for file in os.listdir(local_dir):
        if file.endswith(".csv"):
            local_path = os.path.join(local_dir, file)
            # Add date partition to S3 key if needed, or just upload directly
            # e.g., raw/odds/odds_2026-03-14.csv
            entity_type = file.split('_')[0] # 'games', 'odds', 'injuries', 'form'
            s3_key = f"{s3_prefix}{entity_type}/{file}"
            
            try:
                print(f"Uploading {local_path} to s3://{bucket_name}/{s3_key}...")
                s3_client.upload_file(local_path, bucket_name, s3_key)
                files_uploaded += 1
            except NoCredentialsError:
                print("Credentials not available. Please run `aws configure`.")
                return
            except Exception as e:
                print(f"Error uploading {file}: {e}")
                
    print(f"Successfully uploaded {files_uploaded} files to s3://{bucket_name}/")

if __name__ == "__main__":
    bucket_name = "nba-dashboard-raw-data-jhk"  
    upload_to_s3(local_dir="data/raw", bucket_name=bucket_name, s3_prefix="raw/")
