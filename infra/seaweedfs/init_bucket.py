"""One-off: create the Renderly bucket on the local S3-compatible store."""

import os
import time

import boto3
from botocore.exceptions import ClientError

endpoint = os.environ.get("S3_ENDPOINT_URL", "http://storage:8333")
bucket = os.environ.get("S3_BUCKET", "renderly-assets")
client = boto3.client(
    "s3",
    endpoint_url=endpoint,
    region_name=os.environ.get("S3_REGION", "us-east-1"),
    aws_access_key_id=os.environ.get("S3_ACCESS_KEY_ID", "renderly_minio_user"),
    aws_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY", "renderly_dev_password"),
)

for attempt in range(30):
    try:
        client.create_bucket(Bucket=bucket)
        print(f"bucket ready: {bucket}")
        break
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
            print(f"bucket exists: {bucket}")
            break
        print(f"attempt {attempt}: {code}; retrying")
        time.sleep(2)
else:
    raise SystemExit("bucket init failed after retries")
