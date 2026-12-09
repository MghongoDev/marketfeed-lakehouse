"""Equibles DAG behaviour that costs requests: retries and backfill windows."""
import importlib.util
from datetime import date

import pytest
import requests

if importlib.util.find_spec("airflow") is None:
    pytest.skip("Airflow is not installed", allow_module_level=True)

import pendulum
from airflow.sdk.exceptions import AirflowFailException

from dags import marketfeed_equibles_dag as dag_module


def _context(params=None):
    return {
        "data_interval_end": pendulum.datetime(2026, 12, 9, 3, 30, tz="UTC"),
        "params": params or {},
        "run_id": "manual__test",
        "task_instance": None,
    }


def _http_error(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(f"{status} error", response=response)


@pytest.fixture
def logged(monkeypatch):
    rows = []
    monkeypatch.setattr(dag_module, "append_run_log", rows.extend)
    monkeypatch.setattr(dag_module, "get_api_key", lambda: "test-key")
    monkeypatch.setattr(dag_module, "build_store", lambda: None)
    return rows


def test_window_defaults_to_a_45_day_lookback():
    start, end = dag_module._window(_context())

    assert end == date(2026, 12, 8)
    assert start == date(2026, 10, 25)


def test_window_uses_backfill_params():
    start, end = dag_module._window(
        _context({"start": "2026-01-01", "end": "2026-02-14"})
    )

    assert (start, end) == (date(2026, 1, 1), date(2026, 2, 14))


def test_client_error_fails_without_retry(monkeypatch, logged):
    def broken(*args, **kwargs):
        raise _http_error(401)

    monkeypatch.setattr(dag_module, "pull_insider_pages", broken)

    with pytest.raises(AirflowFailException):
        dag_module.run_insiders(**_context())
    assert logged[-1]["status"] == "failed"
    assert logged[-1]["error_class"] == "HTTPError"


def test_server_error_stays_retryable(monkeypatch, logged):
    def unavailable(*args, **kwargs):
        raise _http_error(503)

    monkeypatch.setattr(dag_module, "pull_insider_pages", unavailable)

    with pytest.raises(requests.HTTPError):
        dag_module.run_insiders(**_context())


def test_backfill_lands_under_the_run_date_not_the_window(monkeypatch, logged):
    calls = []

    def record(client, store, ticker, start, end, ingest_date):
        calls.append((start, end, ingest_date))
        return {"pages": 1, "rows": 0, "new_files": 1, "rate_limit_remaining": 100}

    monkeypatch.setattr(dag_module, "pull_insider_pages", record)

    dag_module.run_insiders(**_context({"start": "2026-01-01", "end": "2026-02-14"}))

    assert {call[2] for call in calls} == {"2026-12-08"}
    assert calls[0][:2] == (date(2026, 1, 1), date(2026, 2, 14))
