import os
import boto3


def get_archive_client():
    return boto3.client(
        "s3",
        endpoint_url=os.environ["AUDIT_STORAGE_ENDPOINT"],
        aws_access_key_id=os.environ["AUDIT_STORAGE_ACCESS_KEY"],
        aws_secret_access_key=os.environ["AUDIT_STORAGE_SECRET_KEY"],
        region_name="us-east-1",
    )
