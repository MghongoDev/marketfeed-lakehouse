# ADR-0004: Skip the Equibles run when the budget is gone

## Status

Accepted, 2026-12-06

## Context

Equibles counts each request, including errors other than 5xx, and shares the allowance with MCP calls. A 429 resets at 00:00 UTC. Waiting for that reset would hold an Airflow task for hours and block downstream work. A failed task would also hide the difference between a budget stop and a broken key.

## Decision

`BudgetExhausted` writes a row with status `skipped` to `data/ops/pipeline_run_log.parquet` and raises `AirflowSkipException` from `airflow.sdk.exceptions`. The next day's 45-day lookback picks up whatever was missed. A broken key or any other error writes status `failed` and re-raises. The freshness gate checks only `equibles_insider_raw`, so a stalled Equibles feed cannot block the existing price marts. The DAG runs at 03:30 UTC from Tuesday to Saturday, and prices and splits land only on Saturday.

## Consequences

A budget stop is visible in the run log and in the Airflow UI without a false failure. `pipeline_run_log.parquet` grows with every task run, and the file lives outside bronze. `quality_gate` uses `none_failed` so it still runs when the Saturday price task is skipped. The skip path does not make a request after the client budget guard trips.
