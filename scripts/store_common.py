"""Shared S3 client setup for the object-store scripts."""
import os

import boto3
from botocore.exceptions import ClientError


_EXISTING_BUCKET_CODES = {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}


def make_client():
    return boto3.client(
        "s3",
        endpoint_url=os.environ["OBJECT_STORE_ENDPOINT"],
        region_name=os.getenv("OBJECT_STORE_REGION", "us-east-1"),
        aws_access_key_id=os.environ["OBJECT_STORE_ACCESS_KEY"],
        aws_secret_access_key=os.environ["OBJECT_STORE_SECRET_KEY"],
    )


def ensure_bucket(client, bucket, region=None):
    region = region or os.getenv("OBJECT_STORE_REGION", "us-east-1")
    try:
        client.head_bucket(Bucket=bucket)
        return "exists"
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")
        if code not in ("404", "NotFound", "NoSuchBucket"):
            raise
    try:
        if region in ("", "us-east-1", "auto"):
            client.create_bucket(Bucket=bucket)
        else:
            client.create_bucket(
                Bucket=bucket,
                CreateBucketConfiguration={"LocationConstraint": region},
            )
        return "created"
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")
        if code in _EXISTING_BUCKET_CODES or code == "AccessDenied":
            return "exists"
        raise
