"""Create the bronze bucket when it is missing."""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.store_common import ensure_bucket, make_client


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create the bronze bucket if missing")
    parser.add_argument(
        "--bucket",
        default=os.getenv("OBJECT_STORE_BUCKET", "marketfeed"),
        help="Bucket name from OBJECT_STORE_BUCKET by default",
    )
    args = parser.parse_args(argv)

    status = ensure_bucket(make_client(), args.bucket)
    print(json.dumps({"bucket": args.bucket, "status": status}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
