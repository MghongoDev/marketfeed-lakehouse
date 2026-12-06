"""Freshness checks apply to one bronze table at a time."""
import importlib.util
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from ingestion.object_store import LocalStore


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHECK_PATH = PROJECT_ROOT / "great_expectations" / "checks" / "freshness_check.py"
spec = importlib.util.spec_from_file_location("freshness_under_test", CHECK_PATH)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def _write_parquet(path, ingested_at):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"ingested_at": ingested_at}]).to_parquet(path, index=False)


def test_each_table_is_checked_on_its_own(tmp_path):
    bronze = tmp_path / "bronze"
    today = date.today().isoformat()
    old = "2026-01-01"
    _write_parquet(bronze / "fresh" / f"ingest_date={today}" / "a.parquet", today)
    _write_parquet(bronze / "stale" / f"ingest_date={old}" / "a.parquet", old)

    assert check.check_bronze_freshness(str(bronze), table="fresh") is True
    with pytest.raises(ValueError, match="stale is"):
        check.check_bronze_freshness(str(bronze), table="stale")


def test_store_backed_check_reads_partition_keys(tmp_path):
    store = LocalStore(tmp_path / "bronze")
    today = date.today().isoformat()
    key = f"equibles_insider_raw/ingest_date={today}/a.parquet"
    store.put_if_absent(key, b"payload")

    assert check.check_bronze_freshness(table="equibles_insider_raw", store=store) is True
