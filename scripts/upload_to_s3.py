"""
Push the day's CSVs from data/raw/ to S3.

Files land at s3://{bucket}/raw/{entity}/{filename}.csv where entity
is parsed from the filename prefix (games, odds, injuries, form).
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
    Upload every CSV in local_dir to S3. Returns the upload count.
    Exits 1 on credential or bucket access failure so CI marks the step failed.
    """
    csv_files = sorted(glob.glob(os.path.join(local_dir, "*.csv")))
    if not csv_files:
        log.error("no CSV files in %s, nothing to upload", local_dir)
        raise SystemExit(1)

    log.info("found %d CSVs to upload", len(csv_files))

    try:
        s3 = boto3.client("s3", region_name=AWS_REGION)
        s3.head_bucket(Bucket=bucket)
    except NoCredentialsError:
        log.error("AWS credentials missing (set AWS_ACCESS_KEY_ID + AWS_SECRET_ACCESS_KEY)")
        raise SystemExit(1)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("403", "AccessDenied"):
            log.error("access denied on bucket %s, check IAM", bucket)
        elif code in ("404", "NoSuchBucket"):
            log.error("bucket %s does not exist in %s", bucket, AWS_REGION)
        else:
            log.error("bucket check failed (%s): %s", code, e)
        raise SystemExit(1)
    except Exception as e:
        log.error("could not connect to S3: %s", e)
        raise SystemExit(1)

    uploaded = 0
    failed   = 0
    for local_path in csv_files:
        filename    = os.path.basename(local_path)
        entity_type = filename.split("_")[0]   # games | odds | injuries | form
        s3_key      = f"{prefix}{entity_type}/{filename}"
        try:
            s3.upload_file(local_path, bucket, s3_key)
            uploaded += 1
            log.info("  ok  %s -> s3://%s/%s", filename, bucket, s3_key)
        except Exception as e:
            log.error("  err %s: %s", filename, e)
            failed += 1

    log.info("upload done: %d ok, %d failed", uploaded, failed)

    if uploaded == 0:
        log.error("zero successful uploads, failing the step")
        raise SystemExit(1)

    return uploaded


if __name__ == "__main__":
    upload_to_s3(local_dir=RAW_DIR, bucket=S3_RAW_BUCKET)
