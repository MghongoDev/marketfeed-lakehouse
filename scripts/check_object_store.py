"""Smoke test the S3 features the bronze pipeline depends on."""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from botocore.exceptions import EndpointConnectionError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.object_store import S3Store
from scripts.store_common import ensure_bucket, make_client


class SmokeFailure(Exception):
    pass


def _check(results, name, condition, detail=""):
    results[name] = {"ok": bool(condition), "detail": detail}
    if not condition:
        raise SmokeFailure(f"{name}: {detail}")


def run(bucket, prefix, region):
    client = make_client()
    results = {}
    created = ensure_bucket(client, bucket, region)
    results["bucket"] = {"ok": True, "detail": created}
    store = S3Store(bucket, os.environ["OBJECT_STORE_ENDPOINT"],
                    os.environ["OBJECT_STORE_ACCESS_KEY"],
                    os.environ["OBJECT_STORE_SECRET_KEY"], region=region)

    key = f"{prefix}/write-once.txt"
    body = b"marketfeed-smoke"
    _check(results, "conditional_put_first", store.put_if_absent(key, body))
    _check(results, "conditional_put_second", not store.put_if_absent(key, b"other"))

    listed = client.list_objects_v2(Bucket=bucket, Prefix=prefix)
    keys = [item["Key"] for item in listed.get("Contents", [])]
    _check(results, "list_prefix", key in keys, str(keys))

    fetched = client.get_object(Bucket=bucket, Key=key)
    _check(results, "get", fetched["Body"].read() == body)

    client.delete_object(Bucket=bucket, Key=key)
    after_delete = client.list_objects_v2(Bucket=bucket, Prefix=key)
    _check(results, "delete", not after_delete.get("Contents"))

    multipart_key = f"{prefix}/multipart.txt"
    upload = client.create_multipart_upload(Bucket=bucket, Key=multipart_key)
    part = client.upload_part(
        Bucket=bucket, Key=multipart_key,
        UploadId=upload["UploadId"], PartNumber=1, Body=body,
    )
    client.complete_multipart_upload(
        Bucket=bucket, Key=multipart_key, UploadId=upload["UploadId"],
        MultipartUpload={"Parts": [{"ETag": part["ETag"], "PartNumber": 1}]},
    )
    uploaded = client.get_object(Bucket=bucket, Key=multipart_key)
    _check(results, "multipart", uploaded["Body"].read() == body)

    client.delete_object(Bucket=bucket, Key=multipart_key)
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", default=os.getenv("OBJECT_STORE_BUCKET", "marketfeed"))
    parser.add_argument(
        "--prefix",
        default="smoke/" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
    )
    parser.add_argument("--retries", type=int, default=10)
    args = parser.parse_args(argv)

    region = os.getenv("OBJECT_STORE_REGION", "us-east-1")
    last_error = None
    for attempt in range(args.retries):
        try:
            results = run(args.bucket, args.prefix, region)
            print(json.dumps({"ok": True, "steps": results}, indent=2))
            return 0
        except EndpointConnectionError as error:
            last_error = error
            time.sleep(2)
        except SmokeFailure as error:
            print(json.dumps({"ok": False, "error": str(error)}, indent=2))
            return 1

    print(json.dumps({"ok": False, "error": str(last_error)}, indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
