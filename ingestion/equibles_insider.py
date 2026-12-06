"""Land Equibles insider pages in bronze. See docs/adr/0002-write-once-bronze.md."""
import argparse
import hashlib
import io
import json
from datetime import date, datetime, timezone

import pandas as pd
from dotenv import load_dotenv

from ingestion.equibles import EquiblesClient, get_api_key, insider_pages
from ingestion.object_store import build_store


DEFAULT_TICKERS = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA",
    "TSLA", "META", "AMD", "CRM", "JPM",
]


def make_run_id(ticker, start, end):
    raw = f"{ticker}|{start}|{end}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def pull_insider_pages(client, store, ticker, start, end, ingest_date, limit=500):
    run_id = make_run_id(ticker, start, end)
    partition = str(ingest_date)
    fetched_at = datetime.now(timezone.utc).isoformat()
    pages = 0
    rows = 0
    new_files = 0

    for offset, response in insider_pages(client, ticker, start, end, limit):
        pages += 1
        body = response.text
        payload = response.json()
        rows += len(payload.get("data", []))
        meta = payload.get("meta", {})
        record = {
            "source": "equibles",
            "endpoint": "insider-transactions",
            "ticker": ticker,
            "request_start_date": str(start),
            "request_end_date": str(end),
            "request_offset": offset,
            "has_more": bool(meta.get("hasMore")),
            "http_status": response.status_code,
            "rate_limit_remaining": client.remaining,
            "run_id": run_id,
            "ingested_at": fetched_at,
            "payload_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "payload": body,
        }
        key = (
            f"equibles_insider_raw/ingest_date={partition}/"
            f"{ticker}_{run_id}_{offset:06d}.parquet"
        )
        buffer = io.BytesIO()
        pd.DataFrame([record]).to_parquet(buffer, index=False)
        if store.put_if_absent(key, buffer.getvalue()):
            new_files += 1

    return {
        "ticker": ticker,
        "run_id": run_id,
        "pages": pages,
        "rows": rows,
        "new_files": new_files,
        "rate_limit_remaining": client.remaining,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Land Equibles insider pages in bronze")
    parser.add_argument("--ticker", nargs="*", default=DEFAULT_TICKERS)
    parser.add_argument("--start", required=True, help="First transaction date, YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="Last transaction date, YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--reserve", type=int, default=30)
    args = parser.parse_args(argv)

    load_dotenv()
    end = args.end or datetime.now(timezone.utc).date().isoformat()
    client = EquiblesClient(get_api_key(), reserve=args.reserve)
    store = build_store()
    ingest_date = date.today().isoformat()

    results = []
    for ticker in args.ticker:
        results.append(
            pull_insider_pages(
                client, store, ticker, args.start, end, ingest_date, args.limit
            )
        )

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
