"""Write-once bronze storage behind one interface. See docs/adr/0002-write-once-bronze.md."""
import io
import os
from pathlib import Path

import boto3
from botocore.exceptions import ClientError


_MISSING_CODES = {"404", "NoSuchKey", "NotFound"}
_EXISTS_CODES = {"PreconditionFailed", "412"}


class LocalStore:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def put_if_absent(self, key: str, data: bytes) -> bool:
        target = self._target(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(target, "xb") as handle:
                handle.write(data)
            return True
        except FileExistsError:
            return False

    def _target(self, key: str) -> Path:
        path = Path(key)
        if path.is_absolute():
            raise ValueError("object key must be relative")
        target = (self.root / path).resolve()
        if target == self.root or not target.is_relative_to(self.root):
            raise ValueError("object key resolves outside the bronze root")
        return target

    def list_keys(self, prefix: str) -> list[str]:
        self._target(prefix)
        return sorted(
            key
            for key in (
                str(path.relative_to(self.root))
                for path in self.root.rglob("*")
                if path.is_file()
            )
            if key.startswith(prefix)
        )


class S3Store:
    def __init__(
        self,
        bucket,
        endpoint,
        key_id,
        secret,
        region="auto",
        conditional_put=True,
        client=None,
        prefix="",
    ):
        self.bucket = bucket
        # Keys are relative to the bronze root; the prefix maps them to it,
        # so s3://<bucket>/<prefix> is the BRONZE_ROOT that dbt reads.
        self.prefix = prefix.strip("/")
        self.conditional_put = conditional_put
        self.client = client or boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=region,
            aws_access_key_id=key_id,
            aws_secret_access_key=secret,
        )

    def put_if_absent(self, key: str, data: bytes) -> bool:
        key = self._full(key)
        if self.conditional_put:
            return self._conditional_put(key, data)
        return self._checked_put(key, data)

    def _full(self, key):
        return f"{self.prefix}/{key}" if self.prefix else key

    def _relative(self, key):
        return key[len(self.prefix) + 1:] if self.prefix else key

    def _conditional_put(self, key, data):
        try:
            self.client.put_object(
                Bucket=self.bucket, Key=key, Body=data, IfNoneMatch="*"
            )
            return True
        except ClientError as error:
            if _error_code(error) in _EXISTS_CODES:
                return False
            raise

    def _checked_put(self, key, data):
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return False
        except ClientError as error:
            if _error_code(error) not in _MISSING_CODES:
                raise
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return True

    def list_keys(self, prefix: str) -> list[str]:
        keys = []
        token = None
        while True:
            options = {"Bucket": self.bucket, "Prefix": self._full(prefix)}
            if token:
                options["ContinuationToken"] = token
            response = self.client.list_objects_v2(**options)
            keys.extend(
                self._relative(item["Key"]) for item in response.get("Contents", [])
            )
            if not response.get("IsTruncated"):
                return keys
            token = response["NextContinuationToken"]


def put_frame(store, key: str, frame) -> bool:
    """Write a DataFrame as one Parquet object, once."""
    buffer = io.BytesIO()
    frame.to_parquet(buffer, index=False)
    return store.put_if_absent(key, buffer.getvalue())


def _error_code(error):
    return str(error.response.get("Error", {}).get("Code", ""))


def build_store():
    provider = os.getenv("OBJECT_STORE_PROVIDER", "local")
    if provider == "local":
        return LocalStore(os.getenv("BRONZE_LOCAL_ROOT", "./data/bronze"))
    if provider == "s3":
        return S3Store(
            bucket=os.environ["OBJECT_STORE_BUCKET"],
            endpoint=os.environ["OBJECT_STORE_ENDPOINT"],
            key_id=os.environ["OBJECT_STORE_ACCESS_KEY"],
            secret=os.environ["OBJECT_STORE_SECRET_KEY"],
            region=os.getenv("OBJECT_STORE_REGION", "auto"),
            conditional_put=os.getenv("OBJECT_STORE_CONDITIONAL_PUT", "true").lower()
            != "false",
            prefix=os.getenv("OBJECT_STORE_PREFIX", "bronze"),
        )
    raise ValueError(f"OBJECT_STORE_PROVIDER must be local or s3, got {provider!r}")
