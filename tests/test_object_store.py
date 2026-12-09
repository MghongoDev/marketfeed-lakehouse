"""Tests for the write-once object store layer."""
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from ingestion.object_store import LocalStore, S3Store, build_store


def test_local_put_if_absent_writes_the_first_value_only(tmp_path):
    store = LocalStore(tmp_path / "bronze")
    key = "equibles_insider_raw/ingest_date=2026-12-06/NVDA_run_000000.parquet"

    assert store.put_if_absent(key, b"first") is True
    assert store.put_if_absent(key, b"second") is False
    assert (tmp_path / "bronze" / key).read_bytes() == b"first"


def test_local_put_if_absent_rejects_a_key_outside_the_root(tmp_path):
    store = LocalStore(tmp_path / "bronze")

    with pytest.raises(ValueError, match="outside"):
        store.put_if_absent("../escape.parquet", b"payload")
    assert not (tmp_path / "escape.parquet").exists()


class _FakeClient:
    def __init__(self, existing=False):
        self.existing = existing
        self.put_calls = []
        self.head_calls = []

    def list_objects_v2(self, **kwargs):
        return {
            "Contents": [{"Key": "a.parquet"}, {"Key": "b.parquet"}],
            "IsTruncated": False,
        }

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)
        if self.existing and len(self.put_calls) > 1:
            raise ClientError(
                {"Error": {"Code": "PreconditionFailed", "Message": "exists"}},
                "PutObject",
            )

    def head_object(self, **kwargs):
        self.head_calls.append(kwargs)
        if not self.existing:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "missing"}},
                "HeadObject",
            )
        return {"ContentLength": 4}


def test_s3_conditional_put_returns_false_on_precondition_failed():
    client = _FakeClient(existing=True)
    store = S3Store("bucket", "http://localhost:9000", "key", "secret", client=client)

    assert store.put_if_absent("a.parquet", b"data") is True
    assert store.put_if_absent("a.parquet", b"data") is False
    assert client.put_calls[0]["IfNoneMatch"] == "*"


def test_s3_fallback_checks_existence_before_put():
    client = _FakeClient()
    store = S3Store(
        "bucket", "http://localhost:9000", "key", "secret",
        conditional_put=False, client=client,
    )

    assert store.put_if_absent("a.parquet", b"data") is True
    client.existing = True
    assert store.put_if_absent("a.parquet", b"data") is False
    assert len(client.head_calls) == 2


def test_local_list_keys_returns_files_under_the_prefix(tmp_path):
    store = LocalStore(tmp_path / "bronze")
    store.put_if_absent("equibles_insider_raw/ingest_date=2026-12-06/a.parquet", b"a")
    store.put_if_absent("daily_prices_raw/ingest_date=2026-12-06/b.parquet", b"b")

    keys = store.list_keys("equibles_insider_raw/ingest_date=")

    assert keys == ["equibles_insider_raw/ingest_date=2026-12-06/a.parquet"]


def test_s3_list_keys_reads_every_page():
    store = S3Store("bucket", "http://localhost:9000", "key", "secret",
                    client=_FakeClient())

    assert store.list_keys("equibles_insider_raw/") == ["a.parquet", "b.parquet"]


def test_build_store_reads_the_provider_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("OBJECT_STORE_PROVIDER", "local")
    monkeypatch.setenv("BRONZE_LOCAL_ROOT", str(tmp_path / "bronze"))

    store = build_store()

    assert isinstance(store, LocalStore)
    assert store.root == Path(tmp_path / "bronze")


def test_build_store_rejects_an_unknown_provider(monkeypatch):
    monkeypatch.setenv("OBJECT_STORE_PROVIDER", "unknown")

    with pytest.raises(ValueError, match="OBJECT_STORE_PROVIDER"):
        build_store()


class _PrefixClient:
    """Answers a list call with one key under the requested prefix."""

    def __init__(self):
        self.put_calls = []
        self.list_calls = []

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)

    def list_objects_v2(self, **kwargs):
        self.list_calls.append(kwargs)
        return {
            "Contents": [{"Key": kwargs["Prefix"] + "2026-12-06/a.parquet"}],
            "IsTruncated": False,
        }


def test_s3_prefix_is_added_on_write_and_removed_on_list():
    client = _PrefixClient()
    store = S3Store("bucket", "http://localhost:9000", "key", "secret",
                    prefix="bronze", client=client)

    store.put_if_absent("equibles_insider_raw/a.parquet", b"data")
    keys = store.list_keys("equibles_insider_raw/ingest_date=")

    assert client.put_calls[0]["Key"] == "bronze/equibles_insider_raw/a.parquet"
    assert client.list_calls[0]["Prefix"] == "bronze/equibles_insider_raw/ingest_date="
    assert keys == ["equibles_insider_raw/ingest_date=2026-12-06/a.parquet"]


def test_build_store_puts_s3_objects_under_bronze_by_default(monkeypatch):
    monkeypatch.setenv("OBJECT_STORE_PROVIDER", "s3")
    monkeypatch.setenv("OBJECT_STORE_BUCKET", "marketfeed")
    monkeypatch.setenv("OBJECT_STORE_ENDPOINT", "http://localhost:9000")
    monkeypatch.setenv("OBJECT_STORE_ACCESS_KEY", "key")
    monkeypatch.setenv("OBJECT_STORE_SECRET_KEY", "secret")
    monkeypatch.delenv("OBJECT_STORE_PREFIX", raising=False)

    assert build_store().prefix == "bronze"
