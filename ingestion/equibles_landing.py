"""Helpers for landing raw Equibles API pages in bronze."""
import hashlib
import io
from datetime import datetime, timezone

import pandas as pd


def make_run_id(ticker, start, end):
    raw = f"{ticker}|{start}|{end}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def land_page(store, client, response, *, table, endpoint, ticker, start, end,
              offset, has_more, run_id, ingest_date, fetched_at):
    body = response.text
    record = {
        "source": "equibles",
        "endpoint": endpoint,
        "ticker": ticker,
        "request_start_date": str(start),
        "request_end_date": str(end),
        "request_offset": offset,
        "has_more": bool(has_more),
        "http_status": response.status_code,
        "rate_limit_remaining": client.remaining,
        "run_id": run_id,
        "ingested_at": fetched_at,
        "payload_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "payload": body,
    }
    key = (
        f"{table}/ingest_date={ingest_date}/"
        f"{ticker}_{run_id}_{offset:06d}.parquet"
    )
    buffer = io.BytesIO()
    pd.DataFrame([record]).to_parquet(buffer, index=False)
    return key, store.put_if_absent(key, buffer.getvalue())


def utc_timestamp():
    return datetime.now(timezone.utc).isoformat()
