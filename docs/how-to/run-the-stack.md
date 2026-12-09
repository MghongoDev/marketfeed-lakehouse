# Run the local stack

`make up` builds the Airflow image, starts the metadata database, Redis, the
Airflow services, RustFS and the dashboard. The first build downloads the
Airflow image and installs dbt, so it takes several minutes. Later starts reuse
the image and the volumes.

## Before you start

You need Docker with Compose v2 and at least 4 GB of memory for the Airflow
containers.

```bash
cp .env.example .env
```

Set `AIRFLOW_UID` to your host user id. On Linux:

```bash
id -u
```

If the value is not `1000`, edit `AIRFLOW_UID` in `.env`. The containers run as
that user so they can write the mounted `data`, `logs` and `dbt` directories.

Add your API keys to `.env`. The stack starts without them, but the ingestion
DAGs fail when they run.

## Start

```bash
make up
```

Wait for the health checks, then open:

| Service | URL | Credentials |
| --- | --- | --- |
| Airflow | http://localhost:8081 | `airflow` / `airflow` |
| Dashboard | http://localhost:8501 | none |
| RustFS console | http://localhost:9001 | the `OBJECT_STORE_*` values in `.env` |

On first start, Airflow writes `config/airflow.cfg` with its own generated
keys. Git ignores that file. Compose sets the keys Airflow uses from `.env`,
so you can delete the file and Airflow writes a new one.

`make health` checks the Airflow and dashboard endpoints. `make ps` shows the
service state. `make logs` follows all logs.

## First run

The DAGs are paused at creation. Unpause the ones you need in the Airflow UI.
The Equibles DAG checks the request budget before it fetches anything.

The dashboard reads Parquet exports. Build the models and export them once:

```bash
make seed
make dbt
make export
```

`make seed` writes synthetic bronze fixtures. Remove them before you ingest
real data, or point `BRONZE_ROOT` at a different directory.

## Use RustFS as the bronze store

The default stack writes bronze to local files. All three sources land
through the same object store, so one switch moves Alpha Vantage, FRED and
Equibles pages, and dbt reads, to RustFS. Set these in `.env` and restart:

```dotenv
OBJECT_STORE_PROVIDER=s3
OBJECT_STORE_ENDPOINT=http://rustfs:9000
OBJECT_STORE_BUCKET=marketfeed
OBJECT_STORE_ACCESS_KEY=marketfeed
OBJECT_STORE_SECRET_KEY=marketfeed_local_key
OBJECT_STORE_REGION=us-east-1
BRONZE_ROOT=s3://marketfeed/bronze
DBT_TARGET=s3
DBT_ENV_SECRET_STORE_KEY=marketfeed
DBT_ENV_SECRET_STORE_SECRET=marketfeed_local_key
```

The `object-store-init` service creates the bucket on start. Run
`python scripts/check_object_store.py` inside a container to prove the
credentials work:

```bash
docker compose run --rm airflow-cli -c "python scripts/check_object_store.py"
```

To try the marts without calling the APIs, write the synthetic fixtures to
RustFS, then build:

```bash
docker compose run --rm airflow-cli -c "python scripts/seed_ci_fixtures.py --to-store"
```

Objects land under the `bronze/` prefix, which matches
`BRONZE_ROOT=s3://marketfeed/bronze`.

The `airflow-cli` service starts `bash`, so pass each command as one
string after `-c`. For Airflow commands, call `python -m airflow`; the
`airflow` launcher cannot find its packages when the container runs as
`AIRFLOW_UID`.

## Stop

```bash
make down
```

This keeps the Postgres and RustFS volumes. To remove them as well, run
`docker compose down -v`. That deletes the Airflow metadata database and the
local object store.

## Troubleshooting

- The first `make up` is slow. Watch progress with `make logs`.
- If Airflow restarts, check that `FERNET_KEY` did not change between runs.
- If the dashboard shows no marts, run `make export` after `make dbt`.
- If a container cannot write a mounted directory, fix `AIRFLOW_UID` and run
  `make up` again.
- If the Airflow UI cannot reach the API server, check that
  `AIRFLOW__CORE__EXECUTION_API_SERVER_URL` still points at
  `http://airflow-apiserver:8080/execution/`.
