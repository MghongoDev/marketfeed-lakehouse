"""Tests for landing synthetic Equibles pages in bronze."""
import json
from datetime import date

import pandas as pd
import pytest
import responses

from ingestion import equibles
from ingestion.equibles import EquiblesClient
from ingestion.equibles_insider import make_run_id, pull_insider_pages
from ingestion.object_store import LocalStore


ENDPOINT = f"{equibles.BASE}/stocks/NVDA/insider-transactions"
START = "2026-11-01"
END = "2026-11-30"
INGEST_DATE = date(2026, 12, 6)


def _body(name):
    return {
        "data": [{
            "transactionDate": "2026-11-03",
            "filingDate": "2026-11-05",
            "insiderName": name,
            "role": "Director",
            "transactionType": "Purchase",
            "transactionCode": "P",
            "isOpenMarketTrade": True,
            "isRule10b5One": False,
            "shares": 100,
            "pricePerShare": 10.0,
            "value": 1000.0,
            "sharesOwnedAfter": 500,
            "securityKind": "Non-derivative",
            "securityTitle": "Common",
            "ownershipForm": "Direct",
        }],
        "meta": {"limit": 1, "offset": 0, "count": 1, "hasMore": False},
    }


def _register_two_runs():
    for _ in range(2):
        responses.add(
            responses.GET, ENDPOINT, json=_body("SYNTHETIC ONE"),
            headers={"X-RateLimit-Remaining": "9000"},
        )
        responses.add(
            responses.GET, ENDPOINT, json=_body("SYNTHETIC TWO"),
            headers={"X-RateLimit-Remaining": "8999"},
        )


@responses.activate
def test_pull_insider_pages_lands_each_page_once(tmp_path):
    _register_two_runs()
    store = LocalStore(tmp_path)
    client = EquiblesClient("synthetic-key", reserve=0)

    first = pull_insider_pages(client, store, "NVDA", START, END, INGEST_DATE, limit=1)
    second = pull_insider_pages(client, store, "NVDA", START, END, INGEST_DATE, limit=1)

    assert first["new_files"] == 1
    assert second["new_files"] == 0
    assert first["run_id"] == second["run_id"]
    files = sorted(tmp_path.rglob("*.parquet"))
    assert len(files) == 1
    assert "ingest_date=2026-12-06" in str(files[0])

    frame = pd.read_parquet(files[0])
    row = frame.iloc[0]
    assert isinstance(row["payload"], str)
    assert json.loads(row["payload"])["data"][0]["insiderName"] == "SYNTHETIC ONE"
    assert row["request_offset"] == 0
    assert bool(row["has_more"]) is False
    assert row["rate_limit_remaining"] == 9000
    assert len(row["payload_sha256"]) == 64


def test_run_id_depends_on_the_interval_not_the_clock():
    one = make_run_id("NVDA", START, END)
    two = make_run_id("NVDA", START, END)
    other = make_run_id("NVDA", START, "2026-12-31")

    assert one == two
    assert one != other
    assert len(one) == 12
