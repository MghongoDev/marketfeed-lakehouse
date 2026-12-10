# Run the insider dashboard

The dashboard reads Parquet exports from `data/serve`. It never opens DuckDB, so
it cannot block a dbt run.

## Build the marts

```bash
cd dbt
../.venv/bin/dbt build --profiles-dir .
cd ..
.venv/bin/python scripts/export_gold_marts.py
```

The export writes three marts and, when it exists, `pipeline_run_log.parquet`.
Set `DUCKDB_PATH`, `SERVE_DIR` or `RUN_LOG_PATH` to override the defaults.

## Install and start

Use a separate environment. Streamlit pins `protobuf` and `altair` ranges that
conflict with Airflow and dbt, so it is not in the root `requirements.txt`.

```bash
python3 -m venv .venv-dashboard
source .venv-dashboard/bin/activate
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

Open http://localhost:8501.

## What the app shows

- Weekly net insider value by ticker
- Cluster-buy weeks, where at least three distinct insiders bought within 30 days
- Mean 1, 5 and 20 trading-day returns after the first filing, against the
  equal-weight mean of the tracked tickers
- Monthly insider net value with the latest FRED observation
- The last pipeline run when the run log was exported

## Deploy to Vercel

The dashboard builds as a Vercel container function. Vercel's Python runtime expects a WSGI or ASGI application, and `dashboard/app.py` is a Streamlit script, so the Python runtime fails before it builds.

The build files are `dashboard/Dockerfile.vercel` and `dashboard/vercel.json`. The image serves Streamlit on `$PORT` and copies the synthetic fixtures from `dashboard/serve` to `/app/data/serve`.

```bash
vercel build
vercel deploy --prebuilt
```

The production deployment is protected by Vercel Authentication. A Streamlit session runs on a WebSocket. Vercel caps the connection at the function duration, five minutes by default. Streamlit reconnects and reruns the script, so ticker selection resets. Use a persistent container host when a session must last longer.

## Keep real data local

Equibles has not given written consent to publish prices or figures derived from them. Do not point the Vercel deployment at real exports, and do not share screenshots or a screen recording that show them, until the reply described in [the Equibles terms](../explanation/equibles-terms.md) arrives. The deployed demo uses synthetic fixtures from `dashboard/serve`. The app shows its local-only warning on every page.
