"""Daily Equibles ingestion with a request budget and a run log."""
import importlib.util
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from airflow import DAG
from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.python import PythonOperator
from airflow.sdk import Param
from airflow.sdk.exceptions import AirflowFailException, AirflowSkipException

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.equibles import BudgetExhausted, EquiblesClient, get_api_key
from ingestion.equibles_insider import DEFAULT_TICKERS, pull_insider_pages
from ingestion.equibles_landing import utc_timestamp
from ingestion.equibles_prices import pull_prices, pull_splits
from ingestion.object_store import build_store
from ingestion.run_log import append_run_log


DAG_ID = "marketfeed_equibles_ingestion"
PRICE_LOOKBACK_DAYS = 500


def on_failure(context):
    task = context.get("task_instance")
    logging.getLogger(__name__).error("Equibles task failed: %s", task)


def _run_date(context):
    """The ingest_date partition for this run, whatever window it requests."""
    return context["data_interval_end"].in_timezone("UTC").date() - timedelta(days=1)


def _window(context):
    """Transaction dates to request: the run's params, or a 45-day lookback."""
    params = context.get("params") or {}
    end = _run_date(context)
    if params.get("end"):
        end = date.fromisoformat(params["end"])
    start = end - timedelta(days=44)
    if params.get("start"):
        start = date.fromisoformat(params["start"])
    return start, end


def _is_client_error(error):
    response = getattr(error, "response", None)
    return response is not None and 400 <= response.status_code < 500


def _log_run(context, endpoint, result, status, error_class):
    task = context.get("task_instance")
    append_run_log([{
        "run_id": str(context.get("run_id", "")),
        "dag_id": DAG_ID,
        "task_id": getattr(task, "task_id", ""),
        "endpoint": endpoint,
        "pages": result.get("pages", 0),
        "rows": result.get("rows", 0),
        "new_files": result.get("new_files", 0),
        "rate_limit_remaining": result.get("rate_limit_remaining"),
        "status": status,
        "error_class": error_class,
        "logged_at": utc_timestamp(),
    }])


def _summarise(results):
    return {
        "pages": sum(item["pages"] for item in results),
        "rows": sum(item["rows"] for item in results),
        "new_files": sum(item["new_files"] for item in results),
        "rate_limit_remaining": results[-1]["rate_limit_remaining"] if results else None,
    }


def run_insiders(**context):
    start, end = _window(context)
    ingest_date = _run_date(context).isoformat()
    client = None
    try:
        client = EquiblesClient(get_api_key())
        store = build_store()
        results = [
            pull_insider_pages(client, store, ticker, start, end, ingest_date)
            for ticker in DEFAULT_TICKERS
        ]
    except BudgetExhausted as error:
        _log_run(context, "insider-transactions", {}, "skipped", "BudgetExhausted")
        raise AirflowSkipException(str(error)) from error
    except requests.HTTPError as error:
        _log_run(context, "insider-transactions", {}, "failed", type(error).__name__)
        if _is_client_error(error):
            # Equibles charges a 4xx and a retry gets the same answer.
            raise AirflowFailException(str(error)) from error
        raise
    except Exception as error:
        _log_run(context, "insider-transactions", {}, "failed", type(error).__name__)
        raise

    _log_run(
        context, "insider-transactions", _summarise(results), "ok", ""
    )
    return results


def run_prices_and_splits(**context):
    now = context["data_interval_end"].in_timezone("UTC")
    if now.weekday() != 5:
        raise AirflowSkipException("Prices and splits run on Saturday")

    end = (now.date() - timedelta(days=1)).isoformat()
    start = (now.date() - timedelta(days=PRICE_LOOKBACK_DAYS)).isoformat()
    client = None
    try:
        client = EquiblesClient(get_api_key())
        store = build_store()
        results = []
        for ticker in DEFAULT_TICKERS:
            results.append(
                pull_prices(client, store, ticker, start, end, now.date())
            )
            results.append(pull_splits(client, store, ticker, now.date()))
    except BudgetExhausted as error:
        _log_run(context, "prices+splits", {}, "skipped", "BudgetExhausted")
        raise AirflowSkipException(str(error)) from error
    except requests.HTTPError as error:
        _log_run(context, "prices+splits", {}, "failed", type(error).__name__)
        if _is_client_error(error):
            raise AirflowFailException(str(error)) from error
        raise
    except Exception as error:
        _log_run(context, "prices+splits", {}, "failed", type(error).__name__)
        raise

    _log_run(context, "prices+splits", _summarise(results), "ok", "")
    return results


def quality_gate(**context):
    path = PROJECT_ROOT / "great_expectations" / "checks" / "freshness_check.py"
    spec = importlib.util.spec_from_file_location("equibles_freshness_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    bronze_path = os.getenv("BRONZE_LOCAL_ROOT", str(PROJECT_ROOT / "data" / "bronze"))
    provider = os.getenv("OBJECT_STORE_PROVIDER", "local")
    store = build_store() if provider == "s3" else None
    module.check_bronze_freshness(
        bronze_path=bronze_path,
        max_days_stale=3,
        table="equibles_insider_raw",
        store=store,
    )
    context["ti"].log.info("Equibles insider freshness check passed")


with DAG(
    dag_id=DAG_ID,
    default_args={
        "owner": "data-eng",
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "depends_on_past": False,
    },
    description="Pull Equibles insiders, prices and splits within the request budget",
    schedule="30 3 * * 2-6",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    on_failure_callback=on_failure,
    params={
        "start": Param(
            None, type=["null", "string"], format="date",
            description="Backfill: first transaction date. Empty means a 45-day lookback.",
        ),
        "end": Param(
            None, type=["null", "string"], format="date",
            description="Backfill: last transaction date. Empty means the day before the run.",
        ),
    },
    tags=["equibles", "bronze", "ingestion"],
) as dag:
    insiders = PythonOperator(task_id="pull_insiders", python_callable=run_insiders)
    prices = PythonOperator(
        task_id="pull_prices_and_splits", python_callable=run_prices_and_splits
    )
    quality = PythonOperator(
        task_id="quality_gate", python_callable=quality_gate, trigger_rule="none_failed"
    )
    build = BashOperator(
        task_id="dbt_build",
        bash_command="cd /opt/airflow/dbt && dbt build --profiles-dir .",
    )

    insiders >> prices >> quality >> build
