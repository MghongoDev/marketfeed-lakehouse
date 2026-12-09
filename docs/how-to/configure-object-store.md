# Switch the bronze store

Use one target at a time. Ingestion writes through `put_if_absent`, and dbt reads through `BRONZE_ROOT`. Changing both variables together keeps the writer and reader on the same copy of the data.

## Use local files

Set `OBJECT_STORE_PROVIDER=local`, `BRONZE_LOCAL_ROOT=./data/bronze`, `BRONZE_ROOT=../data/bronze` and `DBT_TARGET=dev`. No credentials or running service are needed. This is the default for tests and for a quick start.

## Use RustFS

Start the service with `docker compose up -d rustfs`. Set `OBJECT_STORE_PROVIDER=s3`, `OBJECT_STORE_ENDPOINT=http://localhost:9000`, `OBJECT_STORE_BUCKET=marketfeed`, `OBJECT_STORE_REGION=us-east-1`, `BRONZE_ROOT=s3://marketfeed/bronze` and `DBT_TARGET=s3`. Copy the same access key and secret into `OBJECT_STORE_ACCESS_KEY`, `OBJECT_STORE_SECRET_KEY`, `DBT_ENV_SECRET_STORE_KEY` and `DBT_ENV_SECRET_STORE_SECRET`.

Run `python scripts/init_bucket.py`, then `python scripts/check_object_store.py`. Both must succeed before ingestion. If the second conditional put in the smoke script fails, the server cannot give us write-once bronze; check the pinned image and the server logs.

## Use R2

Create the bucket with Terraform first. Create an Object Read and Write token in the Cloudflare dashboard, scoped to that bucket.

Keep the R2 settings in `.env.r2`, not `.env`. Git ignores both files. The ingestion scripts and Compose read `.env` on every run, and bronze is write-once, so an R2 value left there sends every local run to the bucket with no way to overwrite a bad write. In `.env.r2`, set `OBJECT_STORE_PROVIDER=s3`, `OBJECT_STORE_ENDPOINT` to the account S3 endpoint, `OBJECT_STORE_REGION=auto`, `OBJECT_STORE_BUCKET` to the bucket name, `BRONZE_ROOT=r2://<bucket>/bronze` and `DBT_TARGET=r2`. Put the token in both `DBT_ENV_SECRET_*` variables and set `CLOUDFLARE_ACCOUNT_ID`. Run `chmod 600 .env.r2`.

Load the file only for the run that should reach R2. For a script, export it first. `load_dotenv()` never replaces a variable that is already set, so the R2 values win over `.env`:

```bash
(set -a; . ./.env.r2; set +a; .venv/bin/python scripts/check_object_store.py)
```

The parentheses run the command in a subshell, so the R2 values end with it. For Compose, pass both files. The later file wins:

```bash
docker compose --env-file .env --env-file .env.r2 up -d
```

Check the target before you start anything: `docker compose --env-file .env --env-file .env.r2 config | grep OBJECT_STORE_PROVIDER` prints `s3`. Without `.env.r2` it prints `local`.

Start the manual `r2-smoke` workflow from the Actions tab on `main`. It uses repository secrets and never runs on pull requests from forks. Check the Cloudflare dashboard for storage and request counts after the first week.

## Read the same data from a new target

Files written to local files are not copied to RustFS or R2 automatically. Run the ingestion command again after changing the target. Each run lands the same logical files under a new `ingest_date`. Silver keeps rows from the latest complete pull, so both targets build the same marts from their own copies.
