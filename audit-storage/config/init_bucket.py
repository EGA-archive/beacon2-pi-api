
import os
import time

import boto3
from botocore.exceptions import ClientError, BotoCoreError

endpoint = os.getenv("S3_ENDPOINT", "http://s3:8333")
bucket = os.environ.get("AUDIT_STORAGE_BUCKET", "beacon-audit-locked")
retention_days = int(os.environ["AUDIT_RETENTION_DAYS"])

s3 = boto3.client(
    "s3",
    endpoint_url=endpoint,
    aws_access_key_id=os.environ["STORAGE_ADMIN_ACCESS_KEY"],
    aws_secret_access_key=os.environ["STORAGE_ADMIN_SECRET_KEY"],
    region_name="us-east-1",
)

# Wait for SeaweedFS.
for attempt in range(30):
    try:
        s3.list_buckets()
        break
    except BotoCoreError:
        if attempt == 29:
            raise
        time.sleep(2)

# Create a bucket with Object Lock enabled.
try:
    s3.head_bucket(Bucket=bucket)

    lock_config = s3.get_object_lock_configuration(Bucket=bucket)
    if lock_config.get("ObjectLockConfiguration", {}).get(
        "ObjectLockEnabled"
    ) != "Enabled":
        raise RuntimeError(
            f"Bucket {bucket} already exists without Object Lock. "
            "Choose a new bucket name."
        )

    print(f"Object Lock already enabled on {bucket}", flush=True)

except ClientError as exc:
    code = exc.response.get("Error", {}).get("Code", "")

    if code not in ("404", "NoSuchBucket", "NotFound"):
        raise

    s3.create_bucket(
        Bucket=bucket,
        ObjectLockEnabledForBucket=True,
    )

    print(f"Created Object Lock bucket: {bucket}", flush=True)

# Configure default Compliance retention.
s3.put_object_lock_configuration(
    Bucket=bucket,
    ObjectLockConfiguration={
        "ObjectLockEnabled": "Enabled",
        "Rule": {
            "DefaultRetention": {
                "Mode": "COMPLIANCE",
                "Days": retention_days,
            }
        },
    },
)

print(
    f"Default retention configured: COMPLIANCE, "
    f"{retention_days} days",
    flush=True,
)
