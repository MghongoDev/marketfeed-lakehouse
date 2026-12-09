# Run the first pipeline on synthetic data

This tutorial builds the bronze-to-gold path from synthetic fixtures. It needs
no API keys and no Equibles consent. You end with three gold marts exported for
the dashboard and a passing test suite.

## What you need

- Python 3.11 or 3.12
- Git
- The repository

## 1. Create the environment

```bash
git clone <repo-url>
cd marketfeed_lakehouse
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

The root requirements include Airflow and dbt, so this step takes a few minutes.

## 2. Create the synthetic bronze fixtures

```bash
make seed
```

The script writes synthetic Parquet files for daily prices, four FRED series,
Equibles insider transactions, prices and splits. It uses invented values and
does not call an API. The files land under `data/bronze` in
`ingest_date=today/` partitions.

## 3. Build and test the marts

```bash
make dbt
```

`make dbt` installs the dbt packages on the first run, then runs `dbt build`
with the local DuckDB profile. It seeds the company metadata, creates the SCD2
snapshot, builds every silver and gold model, and runs the tests. A healthy run
prints `Done. PASS=65 WARN=0 ERROR=0 SKIP=0 NO-OP=1` and `TOTAL=66`.

## 4. Export the marts for the dashboard

```bash
make export
```

The script writes three Parquet files to `data/serve`:
`insider_activity_by_ticker`, `price_vs_insider_activity`, and
`insider_macro_context`.

## 5. Run the tests

```bash
make test
```

The suite covers the ingestion clients, the object store, the run log, the
freshness gate, DAG import, and the git rules that keep secret files out of
the repository. It prints `44 passed` when Airflow is installed. Without
Airflow, the DAG import test skips and the rest still pass. The DAG import
test gives Airflow an empty home folder, so a config in `~/airflow` cannot
change the result.

## 6. Open the dashboard

```bash
make dashboard
```

Open http://localhost:8501. The app reads the Parquet exports, not DuckDB, so
it cannot block a dbt run. It shows a local-use warning because Equibles data
stays private until written consent arrives.

## What to check

- `data/bronze` has the synthetic partitions for all five tables.
- `make dbt` reports no errors and no failed tests.
- `data/serve` has three Parquet files.
- `make test` passes.

## Next

- [Configure the object store](../how-to/configure-object-store.md) to point
  bronze at RustFS or R2.
- [Run the full stack](../how-to/run-the-stack.md) with Docker Compose.
- Read [the data model](../data_model.md) for the model names and grain.