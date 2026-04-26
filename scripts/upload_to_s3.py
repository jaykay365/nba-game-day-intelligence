"""
Load extracted CSV files into the S3 data lake.

Uploads all CSVs from data/raw/ to the raw zone of the S3 bucket,
organized by entity type (games, odds, injuries, form).

Target: s3://{bucket}/raw/{entity_type}/{filename}.csv
"""
import os
import sys
import glob
import logging

import boto3
from botocore.exceptions import ClientError, NoCredentialsError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import S3_RAW_BUCKET, AWS_REGION, RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


def upload_to_s3(local_dir: str, bucket: str, prefix: str = "raw/") -> int:
    """
    Upload all CSV files from local_dir to S3.
    Returns the number of files uploaded.
    Raises SystemExit(1) on credential or bucket access failure.
    """
    csv_files = sorted(glob.glob(os.path.join(local_dir, "*.csv")))
    if not csv_files:
        log.error("No CSV files found in %s — nothing to upload", local_dir)
        raise SystemExit(1)

    log.info("Found %d CSV files to upload", len(csv_files))

    try:
        s3 = boto3.client("s3", region_name=AWS_REGION)
        s3.head_bucket(Bucket=bucket)
    except NoCredentialsError:
        log.error("AWS credentials not configured — set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY")
        raise SystemExit(1)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("403", "AccessDenied"):
            log.error("Access denied to bucket %s — check IAM permissions", bucket)
        elif code in ("404", "NoSuchBucket"):
            log.error("Bucket %s does not exist in region %s", bucket, AWS_REGION)
        else:
            log.error("Bucket check failed (%s): %s", code, e)
        raise SystemExit(1)
    except Exception as e:
        log.error("Could not connect to S3: %s", e)
        raise SystemExit(1)

    uploaded = 0
    failed   = 0
    for local_path in csv_files:
        filename    = os.path.basename(local_path)
        entity_type = filename.split("_")[0]   # games / odds / injuries / form
        s3_key      = f"{prefix}{entity_type}/{filename}"
        try:
            s3.upload_file(local_path, bucket, s3_key)
            uploaded += 1
            log.info("  ✓ %s → s3://%s/%s", filename, bucket, s3_key)
        except Exception as e:
            log.error("  ✗ Failed to upload %s: %s", filename, e)
            failed += 1

    log.info("Upload complete: %d uploaded, %d failed", uploaded, failed)

    if uploaded == 0:
        log.error("Zero files uploaded successfully — marking pipeline as failed")
        raise SystemExit(1)

    return uploaded


if __name__ == "__main__":
    upload_to_s3(local_dir=RAW_DIR, bucket=S3_RAW_BUCKET)
