# Cost model

This note covers the recurring cost of running the lakehouse. It separates
storage, operations and API calls because each one scales differently.

## Local Docker stack

The Compose stack has no metered cloud cost. It uses local disk, local CPU and
local memory. The real costs are the machine you run it on and the time you
spend waiting for builds.

## Object storage on R2

R2 bills three things: stored bytes, Class A operations and Class B operations.
Check the [Cloudflare R2 pricing page](https://developers.cloudflare.com/r2/pricing/)
on the day you estimate because the published rates and free allowances change.

The storage formula is:

```
GB-month = average stored GB over the billing period
storage cost = GB-month * standard storage rate
```

Measure the current footprint with:

```bash
du -sh data/bronze data/serve
```

The write-once rule changes the operation count. With
`OBJECT_STORE_CONDITIONAL_PUT` set to true (the default), a new object costs
one Class A write: `PutObject` with `If-None-Match: *`. A rerun of the same key
costs one more Class A write that the server rejects with 412. It does not
create a new object and it does not issue a `HeadObject`. The default path
therefore costs one Class A write per attempt, not one read plus one write.

Set `OBJECT_STORE_CONDITIONAL_PUT=false` only for a server that rejects
conditional puts. That path calls `HeadObject` first, so a new object costs one
Class B read and one Class A write, and a hit costs one Class B read. Re-running
a DAG does not create new bronze objects on either path, which keeps the
operation count flat when the same payload is fetched again.

`get_bronze_partitions` lists prefixes on every dbt run. Those `ListObjectsV2`
calls are Class A operations. They scale with the number of ingest partitions,
not with the number of rows.

The Terraform configuration creates the bucket but does not add a lifecycle
rule. Add one if you need to expire old exports or abandoned prefixes.

## Equibles API

The Equibles Free plan has a request budget. The client measures the live
`X-RateLimit-Limit` and `X-RateLimit-Remaining` headers on every request and
records them in the run log. The budget skip in the DAG stops a run before it
starts when the remaining budget is below the planned request count.

The cost of a paid plan depends on the contract. Do not infer a price from the
free tier. Record the plan and the invoice in your own notes.

## Airflow compute

The Compose stack runs Airflow on your machine. A managed deployment adds the
cost of the metadata database, the scheduler, the workers and the web server.
Size those from the observed DAG duration and worker concurrency, not from a
guess.

## What to watch

- Storage growth from full price and insider snapshots. The latest complete run
  is what silver reads, but bronze keeps every run.
- Class A operations from listing partitions on every dbt run.
- Equibles requests per run. The run log is the source of truth.
- Dashboard exports. They are small, but they duplicate the gold marts on disk.
