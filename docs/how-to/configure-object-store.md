# Switch the bronze store

Use one target at a time. Ingestion writes through `put_if_absent`, and dbt reads through `BRONZE_ROOT`. Changing both variables together keeps the writer and reader on the same copy of the data.

## Use local files

Set `OBJECT_STORE_PROVIDER=local`, `BRONZE_LOCAL_ROOT=./data/bronze`, `BRONZE_ROOT=../data/bronze` and `DBT_TARGET=dev`. No credentials or running service are needed. This is the default for tests and for a quick start.

## Use RustFS

Start the service with `docker compose up -d rustfs`. Set `OBJECT_STORE_PROVIDER=s3`, `OBJECT_STORE_ENDPOINT=http://localhost:9000`, `OBJECT_STORE_BUCKET=marketfeed`, `OBJECT_STORE_REGION=us-east-1`, `BRONZE_ROOT=s3://marketfeed/bronze` and `DBT_TARGET=s3`. Copy the same access key and secret into `OBJECT_STORE_ACCESS_KEY`, `OBJECT_STORE_SECRET_KEY`, `DBT_ENV_SECRET_STORE_KEY` and `DBT_ENV_SECRET_STORE_SECRET`.

Run `python scripts/init_bucket.py`, then `python scripts/check_object_store.py`. Both must succeed before ingestion. If the second conditional put in the smoke script fails, the server cannot give us write-once bronze; check the pinned image and the server logs.

## Use R2

Create the bucket with Terraform first. Create an Object Read and Write token in the Cloudflare dashboard, scoped to that bucket. Set `OBJECT_STORE_ENDPOINT` to the account S3 endpoint, `OBJECT_STORE_REGION=auto`, `OBJECT_STORE_BUCKET` to the bucket name, `BRONZE_ROOT=r2://<bucket>/bronze` and `DBT_TARGET=r2`. Put the token in both `DBT_ENV_SECRET_*` variables and set `CLOUDFLARE_ACCOUNT_ID`.

Start the manual `r2-smoke` workflow from the Actions tab on `main`. It uses repository secrets and never runs on pull requests from forks. Check the Cloudflare dashboard for storage and request counts after the first week.

## Read the same data from a new target

Files written to local files are not copied to RustFS or R2 automatically. Run the ingestion command again after changing the target. Each run lands the same logical files under a new `ingest_date`. Silver keeps rows from the latest complete pull, so both targets build the same marts from their own copies.
