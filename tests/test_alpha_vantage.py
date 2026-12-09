"""
Unit tests for Alpha Vantage ingestion module.
"""
import io

import pandas as pd
import pytest
import responses

from ingestion.object_store import LocalStore
from ingestion.alpha_vantage import fetch_daily_prices, land_to_bronze


@responses.activate
def test_fetch_daily_prices_success():
    """Test successful API call with valid response."""
    responses.add(
        responses.GET,
        "https://www.alphavantage.co/query",
        json={
            "Meta Data": {"1. Information": "Daily Prices"},
            "Time Series (Daily)": {
                "2026-08-28": {
                    "1. open": "150.00",
                    "2. high": "152.00",
                    "3. low": "149.00",
                    "4. close": "151.50",
                    "5. volume": "1000000"
                }
            }
        },
        status=200,
    )

    result = fetch_daily_prices("AAPL")
    assert "Time Series (Daily)" in result
    assert "2026-08-28" in result["Time Series (Daily)"]


@responses.activate
def test_fetch_daily_prices_api_error():
    """Test API error handling."""
    responses.add(
        responses.GET,
        "https://www.alphavantage.co/query",
        json={"Error Message": "Invalid API call"},
        status=200,
    )

    with pytest.raises(ValueError) as exc_info:
        fetch_daily_prices("BADTICKER")
    assert "Invalid API call" in str(exc_info.value)


@responses.activate
def test_fetch_daily_prices_premium_endpoint_error():
    """Test handling of premium endpoint message."""
    responses.add(
        responses.GET,
        "https://www.alphavantage.co/query",
        json={"Information": "This is a premium endpoint"},
        status=200,
    )

    with pytest.raises(ValueError) as exc_info:
        fetch_daily_prices("AAPL")
    assert "premium endpoint" in str(exc_info.value)


PAYLOAD = {"Time Series (Daily)": {"2026-08-28": {"4. close": "150.00"}}}


class RecordingStore:
    """Keeps every put so a test can read back what landing wrote."""

    def __init__(self):
        self.objects = {}

    def put_if_absent(self, key, data):
        if key in self.objects:
            return False
        self.objects[key] = data
        return True


def test_land_to_bronze_writes_through_the_store():
    store = RecordingStore()

    key = land_to_bronze("AAPL", PAYLOAD, store)

    assert list(store.objects) == [key]
    assert key.startswith("daily_prices_raw/ingest_date=")
    assert key.endswith(".parquet")
    frame = pd.read_parquet(io.BytesIO(store.objects[key]))
    assert frame.iloc[0]["ticker"] == "AAPL"


def test_land_to_bronze_writes_a_local_file(tmp_path):
    key = land_to_bronze("AAPL", PAYLOAD, LocalStore(tmp_path))

    path = tmp_path / key
    assert path.exists()
    assert path.parent.name.startswith("ingest_date=")
    assert path.parent.parent.name == "daily_prices_raw"
