"""
Load extracted CSV files into the S3 data lake.

Uploads all CSVs from data/raw/ to the raw zone of the S3 bucket,
organized by entity type (games, odds, injuries, form).

Target: s3://{bucket}/raw/{entity_type}/{filename}.csv
"""
import os
import sys
import logging

import boto3
from botocore.exceptions import NoCredentialsError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import S3_RAW_BUCKET, AWS_REGION, RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


def upload_to_s3(local_dir: str, bucket: str, prefix: str = "raw/"):
    """Upload all CSV files from local_dir to S3."""
    s3 = boto3.client("s3", region_name=AWS_REGION)

    # Verify bucket access
    try:
        s3.head_bucket(Bucket=bucket)
    except Exception:
        log.error("Cannot access bucket %s — check credentials and bucket name", bucket)
        return

    uploaded = 0
    for filename in sorted(os.listdir(local_dir)):
        if not filename.endswith(".csv"):
            continue

        local_path = os.path.join(local_dir, filename)
        entity_type = filename.split("_")[0]  # games, odds, injuries, form
        s3_key = f"{prefix}{entity_type}/{filename}"

        try:
            s3.upload_file(local_path, bucket, s3_key)
            uploaded += 1
            log.info("Uploaded %s → s3://%s/%s", filename, bucket, s3_key)
        except NoCredentialsError:
            log.error("AWS credentials not configured. Run `aws configure`.")
            return
        except Exception as e:
            log.error("Failed to upload %s: %s", filename, e)

    log.info("Uploaded %d files to s3://%s/%s", uploaded, bucket, prefix)


if __name__ == "__main__":
    upload_to_s3(local_dir=RAW_DIR, bucket=S3_RAW_BUCKET)
