# Object store configuration

The bronze layer uses one interface for three targets. `OBJECT_STORE_PROVIDER` selects where new files land. `BRONZE_ROOT` tells dbt where to read them. The two settings must point at the same target.

| Variable | Used by | Purpose |
| --- | --- | --- |
| `OBJECT_STORE_PROVIDER` | ingestion | `local` or `s3` |
| `BRONZE_LOCAL_ROOT` | ingestion | Local directory for the `local` provider |
| `OBJECT_STORE_ENDPOINT` | ingestion, scripts | S3 endpoint, including scheme |
| `OBJECT_STORE_BUCKET` | ingestion, scripts | Bucket name |
| `OBJECT_STORE_ACCESS_KEY` | ingestion, scripts | S3 access key ID |
| `OBJECT_STORE_SECRET_KEY` | ingestion, scripts | S3 secret key |
| `OBJECT_STORE_REGION` | ingestion, scripts | `us-east-1` for RustFS, `auto` for R2 |
| `OBJECT_STORE_CONDITIONAL_PUT` | ingestion | Set to `false` only for servers that reject `If-None-Match` |
| `OBJECT_STORE_PREFIX` | ingestion | Key prefix inside the bucket, `bronze` by default. Must match the path in `BRONZE_ROOT`. |
| `BRONZE_ROOT` | dbt | Parquet root passed to `read_parquet` |
| `DBT_ENV_SECRET_STORE_KEY` | dbt | S3 key ID, masked by dbt in logs |
| `DBT_ENV_SECRET_STORE_SECRET` | dbt | S3 secret, masked by dbt in logs |
| `DBT_TARGET` | dbt | Output in `dbt/profiles.yml`: `dev`, `s3` or `r2` |
| `CLOUDFLARE_ACCOUNT_ID` | dbt, Terraform | Account ID used by the DuckDB `r2` secret and the bucket resource |

## Values by target

| Target | Provider | Endpoint | Region | Bronze root |
| --- | --- | --- | --- | --- |
| Local files | `local` | not used | not used | `../data/bronze` |
| RustFS in Compose | `s3` | `http://localhost:9000` | `us-east-1` | `s3://marketfeed/bronze` |
| Private R2 bucket | `s3` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` | `auto` | `r2://marketfeed-lakehouse/bronze` |

Set `DBT_TARGET` to `dev`, `s3` or `r2` to match the target. dbt 1.12 allows `DBT_ENV_SECRET_*` variables only in `profiles.yml`, so each output creates its own DuckDB secret there rather than in a macro.

Alpha Vantage, FRED and Equibles all write through `put_if_absent`. With the `s3` provider, a table key such as `equibles_insider_raw/ingest_date=2026-12-06/AAPL_<run>_000000.parquet` lands at `bronze/equibles_insider_raw/...` in the bucket.

## Checks

`python scripts/init_bucket.py` creates the bucket when it is missing for an S3 target. `python scripts/check_object_store.py` runs the six calls the pipeline depends on. It reports each step as JSON and exits non-zero when a step fails. CI runs that script against RustFS on every commit, then writes the synthetic fixtures there with `python scripts/seed_ci_fixtures.py --to-store` and runs `dbt build` on the `s3` target. A manual `r2-smoke` job runs it against R2 with repository secrets when someone starts the workflow on `main`.

The R2 bucket comes from `infra/main.tf`. Run `terraform init` and `terraform apply` with `CLOUDFLARE_API_TOKEN` in the environment and `cloudflare_account_id` set. Create the bucket token in the Cloudflare dashboard with Object Read and Write scoped to that bucket. Do not put the token in Terraform state or in git.
