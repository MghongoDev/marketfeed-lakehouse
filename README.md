# MarketFeed Lakehouse

A production-grade medallion-architecture data lakehouse demonstrating modern data engineering practices: incremental loading, SCD Type 2 dimension tracking, dbt transformations, and layered data quality testing.

## Architecture

![MarketFeed Lakehouse architecture: Alpha Vantage, FRED and Equibles land through Airflow-run ingestion into a write-once bronze object store on local files, RustFS or R2; dbt builds silver and gold in DuckDB, and a Parquet export feeds the Streamlit dashboard](docs/img/architecture.svg)

Regenerate the diagram with `python scripts/generate_architecture_diagram.py` (requires Graphviz).

### Layout of the documentation

`README.md` is the entry point. The rest of the documentation is split by what the reader wants to do.

- [GLOSSARY.md](GLOSSARY.md) defines the words used in code and docs.
- [docs/tutorials/](docs/tutorials/) teaches the pipeline from a clean checkout.
- `docs/how-to/` gives recipes for one task, such as adding a source.
- `docs/reference/` holds configuration and schema facts that change with the code.
- `docs/explanation/` holds limits, terms and the [cost model](docs/explanation/cost-model.md).
- [docs/adr/](docs/adr/README.md) records choices that are hard to reverse.

### Medallion Layers

- **Bronze:** Raw API responses landed as-is (Parquet), append-only, immutable, partitioned by ingestion date. This is the audit trail, it never transforms before landing.

- **Silver:** Cleaned, deduplicated, typed, conformed data. Business keys established. SCD Type 2 applied to slowly-changing dimensions. Deduplication via window functions.

- **Gold:** Denormalized, aggregated marts built for specific consumption patterns:
  - `daily_price_summary` - OHLCV + rolling metrics (7d/30d MA, volatility)
  - `sector_performance` - Daily aggregated returns by sector (point-in-time-correct joins)
  - `macro_market_correlation` - Market returns with macro indicators (as-of joins)
  - `insider_activity_by_ticker` - Weekly open-market insider buys, sells, net value and cluster-buy flag
  - `price_vs_insider_activity` - 1, 5 and 20-day returns after each insider filing day, beside an equal-weight benchmark of the tracked tickers
  - `insider_macro_context` - Monthly insider net value with the latest known FRED observation

### The Medallion Flow, One Record at a Time

Follow a single AAPL record through the pipeline:

![Medallion flow: one record from raw JSON in bronze to a typed row in silver to an aggregated metric in gold](docs/img/medallion-carousel.png)

- **Bronze:** the raw Alpha Vantage JSON payload lands as-is, string-typed, append-only, partitioned by `ingest_date`
- **Silver:** parsed and deduplicated into a typed row in `stg_stock_prices` (one row per `(ticker, trade_date)`)
- **Gold:** aggregated with window functions into `daily_price_summary`, with 7d/30d moving averages, 30d volatility and daily return

An interactive version lives at [docs/img/medallion-carousel.html](docs/img/medallion-carousel.html). Open it in a browser to step through the stages with keyboard or autoplay.

## Data Sources

This lakehouse ingests data from the following external and internal sources:

- **[Alpha Vantage](https://www.alphavantage.co/)**: daily stock market data for equities using the `TIME_SERIES_DAILY` endpoint. The ingestion layer fetches raw OHLCV history for ticker symbols such as `AAPL`, `MSFT`, and `GOOGL` and lands the response to the bronze layer.
- **[FRED (Federal Reserve Economic Data)](https://fred.stlouisfed.org/)**:  macroeconomic series pulled from the `fred/series/observations` API. The project tracks indicators including `CPIAUCSL`, `UNRATE`, `FEDFUNDS`, and `GDP` to join market performance with macroeconomic context.
- **Company metadata seed**: static corporate attributes loaded from `dbt/seeds/company_metadata.csv`, including ticker, company name, sector, industry, and exchange metadata used for dimension and classification logic.
- **[Equibles](https://equibles.com)**: insider transactions, split-adjusted daily prices and split lists for the tracked tickers. The Free plan covers US filers and has a request budget.

These sources are orchestrated through the ingestion modules in `ingestion/alpha_vantage.py` and `ingestion/fred.py`, and then transformed into the bronze → silver → gold medallion pipeline. Equibles pages land through `ingestion/equibles_insider.py` and `ingestion/equibles_prices.py` into the same bronze layout. The [Equibles DAG reference](docs/reference/equibles-dag.md) lists the schedule and run log. Read [the Equibles terms](docs/explanation/equibles-terms.md) before showing any Equibles-derived figure outside this machine.

## Object store

Bronze files can land on local disk, in RustFS through Compose, or in a private R2 bucket. One `put_if_absent` call gives the same write-once rule on all three. Follow [switch the bronze store](docs/how-to/configure-object-store.md) to change targets, and read [the object store reference](docs/reference/object-store.md) for the variables and checks.

## Key Design Decisions

### Why land raw JSON in bronze?
Bronze is the source of truth. If a downstream bug is discovered, we can reprocess without re-calling rate-limited APIs. This design trades storage for resilience.

### Why partition by ingestion date, not trade date?
Preserves auditability. We know *when* we pulled the data even if the API backfills or corrects historical values later.

### Why dedupe in silver via window functions?
Alpha Vantage's compact mode returns the last 100 days on every call, creating intentional overlaps. We land everything in bronze and dedupe downstream by keeping the most recent ingestion per `(ticker, trade_date)`. This is simpler than stateful "only fetch new records" logic and more resilient to API pagination quirks.

### Why use dbt snapshots for SCD Type 2?
dbt's built-in snapshot feature implements SCD Type 2 correctly (validity windows, immutable history) without hand-rolled MERGE logic. It's testable, auditable, and standard.

### Why point-in-time joins in sector_performance?
Historical sector classifications must match the date of the price data, not today's classification. The PIT join ensures we use the sector that was actually true on each historical date by matching against SCD2 validity windows.

## Quick Start

### Prerequisites

- Python 3.11+
- Docker with Compose v2 for the full stack
- API keys configured through `.env` (use `.env.example` as the template)

### One command for the full stack

```bash
cp .env.example .env
# Set AIRFLOW_UID to your host user id and add your API keys
make up
```

Open http://localhost:8081 for Airflow (`airflow` / `airflow`), http://localhost:8501 for the dashboard, and http://localhost:9001 for the RustFS console. If port 8081 is taken, remap `airflow-apiserver` in `docker-compose.yml`. `make health` checks the endpoints, `make logs` follows the services and `make down` stops the stack without deleting its volumes. The full recipe, including the RustFS target and troubleshooting, is in [run the local stack](docs/how-to/run-the-stack.md).

### Setup without Docker

```bash
# Clone and enter project
git clone <repo-url>
cd marketfeed_lakehouse

# Set up Python environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Run bronze ingestion
python ingestion/alpha_vantage.py
python ingestion/fred.py

# Build silver/gold layers with dbt
cd dbt
dbt deps
dbt seed
dbt snapshot
dbt run
dbt test

# Run data quality checks
python great_expectations/checks/freshness_check.py
```

The Makefile wraps the common local tasks: `make test`, `make seed`, `make dbt`, `make export` and `make dashboard`.

### Generate Documentation

```bash
cd dbt
dbt docs generate
dbt docs serve --port 8081
```

Visit http://localhost:8081 to explore the interactive lineage graph and model documentation.

## Data Model

### Bronze Tables (Raw)
- `daily_prices_raw`: one row per API response with a JSON blob and ingestion metadata
- `fred_series_raw`: one row per FRED series pull
- `equibles_insider_raw`: one row per insider page, with the JSON text and request context
- `equibles_prices_raw`: one row per price page, re-pulled in full each week
- `equibles_splits_raw`: one row per split response

### Silver Tables (Cleaned)
- `stg_stock_prices`: one row per (ticker, trade_date)
- `stg_macro_indicators`: one row per (series_id, observation_date)
- `stg_insider_transactions`: typed insider rows from the latest complete pull
- `stg_equibles_prices`: split-adjusted prices from the latest complete pull
- `stg_equibles_splits`: current split list
- `dim_company`: SCD Type 2, one row per (ticker, valid_from, valid_to)

### Gold Tables (Marts)
- `daily_price_summary`: daily OHLCV and rolling metrics per ticker
- `sector_performance`: daily aggregated returns by sector
- `macro_market_correlation`: market-wide returns with macro context
- `insider_activity_by_ticker`: weekly insider buys, sells, net value and cluster buys
- `price_vs_insider_activity`: post-filing returns against the tracked-ticker benchmark
- `insider_macro_context`: monthly insider net value with FRED context

## Dashboard

The Streamlit app reads Parquet exports, so it never competes with dbt for the DuckDB writer lock.

### Run locally

```bash
python scripts/export_gold_marts.py
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

Open http://localhost:8501. The app is local by default.

### Deploy to Vercel

The dashboard runs as a Vercel container function. The build uses `dashboard/Dockerfile.vercel` and `dashboard/vercel.json`. The production URL is https://dashboard-mwandairodavid-6870.vercel.app and requires a Vercel login. The demo fixtures in `dashboard/serve` are synthetic and are not Equibles data.

A Streamlit session uses a WebSocket. Vercel caps the connection at the function duration, five minutes by default. Streamlit reconnects and reruns the script, so ticker selection resets. For a session that must last longer, run the same image on a persistent container host.

Equibles has not given written consent to publish prices or figures derived from them. Keep real exports out of the Vercel deployment until the reply described in [the Equibles terms](docs/explanation/equibles-terms.md) arrives. The data limits are in [the Equibles limitations](docs/explanation/equibles-limitations.md).

## Testing

### Unit Tests (Ingestion)

```bash
PYTHONPATH=. pytest tests/ -v
```

### dbt Tests

```bash
cd dbt
dbt test
```

### Data Quality Gates

```bash
python great_expectations/checks/freshness_check.py
```

## CI/CD

GitHub Actions pipeline automatically:
1. Runs unit tests on ingestion scripts and compiles the dashboard module
2. Generates sample bronze fixtures
3. Builds every dbt resource with `dbt build` and exports the gold marts
4. Runs the Great Expectations freshness gate as a standalone data-quality job (`data-quality`), failing when bronze is stale or missing
5. Lints SQL with sqlfluff
6. Validates `docker-compose.yml` with `docker compose config`
7. Smoke tests the local S3 store against RustFS; the R2 smoke test is manual only

See `.github/workflows/ci.yml` for details.

## What I'd Do Differently at Scale

1. **Storage:** Move from file-based DuckDB to Snowflake/BigQuery with proper table formats (Iceberg/Delta)
2. **Deduplication:** Replace window function dedup with MERGE-based upsert to avoid full-table scans
3. **Orchestration:** Add more sophisticated retry logic, data quality gates that block downstream runs, and SLA monitoring
4. **Incremental dbt:** Convert silver models to incremental materialization with proper merge keys
5. **Partitioning:** Partition silver/gold tables by date for query performance
6. **Observability:** Add Slack alerting on failures and a hosted dashboard behind the Equibles consent gate

## Tech Stack

- **Ingestion:** Python (requests, pandas, pyarrow)
- **Storage:** Local files (Parquet), RustFS and Cloudflare R2, queried through DuckDB
- **Transformation:** dbt-core with dbt-duckdb adapter
- **Orchestration:** Apache Airflow 3.3.1 in Docker Compose
- **Serving:** Streamlit over exported Parquet marts
- **Data Quality:** dbt tests + Great Expectations
- **CI/CD:** GitHub Actions
- **IaC:** Terraform for the private R2 bucket

## Project Structure

```
marketfeed_lakehouse/
├── .env.example             # Environment-variable template; copy to .env locally
├── .github/workflows/ci.yml # GitHub Actions: tests, dbt build, and SQL linting
├── .gitignore                # Local secrets, data, caches, and build artifacts
├── LICENSE                   # MIT license
├── QUICKSTART.md             # Detailed end-to-end runbook
├── README.md                 # Project overview and usage
├── config/                   # Airflow writes airflow.cfg here on first start; git ignores it
├── dashboard/                # Streamlit app, Vercel image, demo fixtures and its separate requirements
├── docker/airflow/           # Airflow image and runtime requirements
├── docker-compose.yml        # Full local stack: Airflow, Postgres, Redis, RustFS, dashboard
├── Makefile                  # One-command local tasks
├── requirements.txt          # Python, Airflow, dbt, testing, and quality dependencies
├── dags/                     # Airflow orchestration
│   ├── marketfeed_bronze_dag.py
│   ├── marketfeed_dbt_dag.py
│   └── marketfeed_equibles_dag.py
├── dbt/                      # dbt transformation project
│   ├── dbt_project.yml       # Project configuration
│   ├── profiles.yml          # Local DuckDB profile
│   ├── packages.yml          # dbt package declarations
│   ├── package-lock.yml      # Resolved dbt package versions
│   ├── .sqlfluff             # SQL lint configuration
│   ├── macros/               # Reusable dbt macros
│   ├── models/
│   │   ├── sources.yml       # Bronze Parquet source definitions
│   │   ├── silver/            # Staging and dimension models plus tests
│   │   └── gold/              # Analytical marts plus tests
│   ├── tests/                # Singular tests for cross-model rules
│   ├── seeds/                # Company metadata CSV
│   └── snapshots/            # SCD Type 2 company snapshot
├── docs/data_model.md        # Data model reference
├── docs/tutorials/           # Learning-oriented walkthroughs
├── docs/how-to/              # Task recipes, including the stack and store switching
├── docs/reference/           # Configuration and object store reference
├── docs/explanation/         # Equibles terms, data limits and cost model
├── docs/adr/                 # Architecture decision records
├── great_expectations/      # Data quality checks
│   └── checks/freshness_check.py
├── infra/                    # Terraform infrastructure definitions
│   ├── main.tf
│   └── variables.tf
├── ingestion/                # API clients and bronze landing logic
│   ├── __init__.py
│   ├── alpha_vantage.py
│   ├── equibles.py
│   ├── equibles_insider.py
│   ├── fred.py
│   ├── object_store.py
│   ├── equibles_landing.py
│   ├── equibles_prices.py
│   └── run_log.py
├── scripts/                  # Development and CI utilities
│   ├── export_gold_marts.py  # Copies gold marts to Parquet for the dashboard
│   ├── seed_ci_fixtures.py   # Generates synthetic bronze Parquet fixtures
│   ├── init_bucket.py        # Creates a bucket on an S3 target
│   └── check_object_store.py # Smoke test for the S3 calls we use
└── tests/                    # Ingestion, DAG import and ignored-secrets tests
  ├── conftest.py
  ├── test_alpha_vantage.py
  ├── test_dag_imports.py
  ├── test_equibles.py
  ├── test_equibles_insider.py
  ├── test_equibles_prices.py
  ├── test_freshness_by_table.py
  ├── test_fred.py
  ├── test_object_store.py
  └── test_run_log.py
```

Runtime data and generated files are intentionally not part of the source tree:
`data/` contains local Parquet and DuckDB output, while `dbt/target/`,
`dbt/dbt_packages/`, `dbt/logs/`, virtual environments, and Python caches are
created locally or by the build process and are excluded by `.gitignore`.

## Learning Resources

This project demonstrates:
- Medallion architecture (bronze/silver/gold)
- Incremental loading patterns
- SCD Type 2 with dbt snapshots
- Point-in-time-correct joins
- As-of joins for time-series correlation
- Idempotent ingestion design
- Layered data quality (dbt + GE)
- CI/CD for data pipelines
- Infrastructure as Code

## License

MIT License - See LICENSE file for details

## Contributing

This is a portfolio project, but feedback and suggestions are welcome via issues or PRs.

---

**Built to demonstrate production data engineering practices.**
