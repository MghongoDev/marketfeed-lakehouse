"""Tests for landing synthetic Equibles prices and splits in bronze."""
import json
from datetime import date

import pandas as pd
import responses

from ingestion import equibles
from ingestion.equibles import EquiblesClient
from ingestion.equibles_prices import pull_prices, pull_splits
from ingestion.object_store import LocalStore


PRICES = f"{equibles.BASE}/stocks/NVDA/prices"
SPLITS = f"{equibles.BASE}/stocks/NVDA/splits"
INGEST_DATE = date(2026, 12, 6)


def _price_page(offset, has_more):
    return {
        "ticker": "NVDA",
        "currency": "USD",
        "data": [{
            "date": "2026-11-03",
            "open": 10.0,
            "high": 11.0,
            "low": 9.5,
            "close": 10.5,
            "adjustedClose": 10.4,
            "volume": 1000,
        }],
        "meta": {"limit": 1, "offset": offset, "count": 1, "hasMore": has_more},
    }


def _split_page():
    return {
        "data": [{
            "effectiveDate": "2026-06-10",
            "numerator": 10,
            "denominator": 1,
            "priceHistoryAdjusted": True,
        }],
        "meta": {"limit": 20, "offset": 0, "count": 1, "hasMore": False},
    }


@responses.activate
def test_price_pages_follow_has_more():
    responses.add(responses.GET, PRICES, json=_price_page(0, True))
    responses.add(responses.GET, PRICES, json=_price_page(1, False))
    client = EquiblesClient("synthetic-key", reserve=0)

    pages = list(equibles.price_pages(client, "NVDA", "2026-11-01", "2026-11-30", limit=1))

    assert [offset for offset, _ in pages] == [0, 1]
    assert responses.calls[1].request.params["offset"] == "1"


@responses.activate
def test_pull_prices_lands_each_page_once(tmp_path):
    for _ in range(2):
        responses.add(responses.GET, PRICES, json=_price_page(0, True))
        responses.add(responses.GET, PRICES, json=_price_page(1, False))

    client = EquiblesClient("synthetic-key", reserve=0)
    store = LocalStore(tmp_path)

    first = pull_prices(client, store, "NVDA", "2026-11-01", "2026-11-30", INGEST_DATE, 1)
    second = pull_prices(client, store, "NVDA", "2026-11-01", "2026-11-30", INGEST_DATE, 1)

    assert first["new_files"] == 2
    assert second["new_files"] == 0
    files = sorted((tmp_path / "equibles_prices_raw").rglob("*.parquet"))
    assert len(files) == 2
    row = pd.read_parquet(files[0]).iloc[0]
    assert row["endpoint"] == "prices"
    assert json.loads(row["payload"])["data"][0]["adjustedClose"] == 10.4


@responses.activate
def test_pull_splits_lands_one_page(tmp_path):
    responses.add(responses.GET, SPLITS, json=_split_page())
    client = EquiblesClient("synthetic-key", reserve=0)
    store = LocalStore(tmp_path)

    result = pull_splits(client, store, "NVDA", INGEST_DATE)

    assert result["new_files"] == 1
    files = list((tmp_path / "equibles_splits_raw").rglob("*.parquet"))
    assert len(files) == 1
    row = pd.read_parquet(files[0]).iloc[0]
    assert row["endpoint"] == "splits"
    assert json.loads(row["payload"])["data"][0]["priceHistoryAdjusted"] is True
