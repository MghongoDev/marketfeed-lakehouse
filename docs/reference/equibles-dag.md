# Equibles DAG reference

`marketfeed_equibles_ingestion` runs at 03:30 UTC from Tuesday to Saturday. It has `catchup=False` and `max_active_runs=1`. Backfills are manual runs with a different date window.

| Task | When | Work |
| --- | --- | --- |
| `pull_insiders` | Every run | Ten tickers, 45-day transaction lookback, one request per ticker when one page is enough |
| `pull_prices_and_splits` | Saturday only | Full price series over 500 calendar days and one split response per ticker |
| `quality_gate` | Every run | Freshness of `equibles_insider_raw`, using local files or the configured store |
| `dbt_build` | Every run | `dbt build` from the dbt directory |

The price task skips on other days. The quality gate uses `none_failed`, so a skipped price task does not stop the build. A budget stop writes status `skipped` and raises `AirflowSkipException`. Any other error writes status `failed` and re-raises. The DAG failure callback writes a log line with the task that failed.

## Run log

`PIPELINE_RUN_LOG` selects the Parquet file. The default is `data/ops/pipeline_run_log.parquet`. Each row records:

| Column | Meaning |
| --- | --- |
| `run_id` | Airflow run id |
| `task_id` | Task that wrote the row |
| `endpoint` | `insider-transactions`, `prices+splits` or the failed endpoint |
| `pages`, `rows`, `new_files` | Counts from the pull |
| `rate_limit_remaining` | Last header value seen by the client |
| `status` | `ok`, `skipped` or `failed` |
| `error_class` | Exception name, empty on success |
| `logged_at` | UTC timestamp |

The client guard keeps 30 requests in reserve. Check `X-RateLimit-Limit` from the live key before sizing a backfill; the key in `.env` reported 10000 on 6 December 2026.
