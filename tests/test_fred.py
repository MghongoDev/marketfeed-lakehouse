"""
Unit tests for FRED ingestion module.
"""
import io

import pandas as pd
import pytest
import responses

from ingestion.object_store import LocalStore
from ingestion.fred import fetch_series, land_to_bronze


@responses.activate
def test_fetch_series_success():
    """Test successful FRED API call."""
    responses.add(
        responses.GET,
        "https://api.stlouisfed.org/fred/series/observations",
        json={
            "observations": [
                {"date": "2026-01-01", "value": "100.0"},
                {"date": "2026-02-01", "value": "101.0"},
            ]
        },
        status=200,
    )

    result = fetch_series("CPIAUCSL")
    assert "observations" in result
    assert len(result["observations"]) == 2


@responses.activate
def test_fetch_series_api_error():
    """Test FRED API error handling."""
    responses.add(
        responses.GET,
        "https://api.stlouisfed.org/fred/series/observations",
        json={"error_message": "Bad Request"},
        status=200,
    )

    with pytest.raises(ValueError) as exc_info:
        fetch_series("INVALID")
    assert "Bad Request" in str(exc_info.value)


PAYLOAD = {"observations": [{"date": "2026-01-01", "value": "100.0"}]}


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

    key = land_to_bronze("CPIAUCSL", PAYLOAD, store)

    assert list(store.objects) == [key]
    assert key.startswith("fred_series_raw/ingest_date=")
    assert key.endswith(".parquet")
    frame = pd.read_parquet(io.BytesIO(store.objects[key]))
    assert frame.iloc[0]["series_id"] == "CPIAUCSL"


def test_land_to_bronze_writes_a_local_file(tmp_path):
    key = land_to_bronze("CPIAUCSL", PAYLOAD, LocalStore(tmp_path))

    path = tmp_path / key
    assert path.exists()
    assert path.parent.name.startswith("ingest_date=")
    assert path.parent.parent.name == "fred_series_raw"
