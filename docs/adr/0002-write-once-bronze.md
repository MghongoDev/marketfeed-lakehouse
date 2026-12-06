# ADR-0002: Land bronze files once

## Status

Accepted, 2026-12-06

## Context

Bronze is the audit trail. A rerun of the same API window must not replace the first landing, or we lose the file we used to build a past result. R2 has no bucket versioning and no object lock, so the store cannot restore an overwritten file. The local file backend and the S3-compatible backend need the same write rule.

## Decision

`ObjectStore.put_if_absent(key, data)` writes a new object and returns `True`. If the key exists, it leaves the object alone and returns `False`. The local backend opens the file with mode `xb`. The S3 backend sends `PutObject` with `If-None-Match: *` and treats HTTP 412 as an existing key. Servers that cannot handle that header use a head-then-put fallback, which the caller selects with `OBJECT_STORE_CONDITIONAL_PUT=false`.

The object key includes the table, `ingest_date`, a `run_id` derived from the requested date window, and the page offset. Rerunning a window lands no new files. A correction to source data lands on a later `ingest_date` as a new file, so silver must choose which snapshot is current.

## Consequences

Every new source uses the same landing call. Tests can check idempotence with a local directory. The head-then-put fallback has a short race between the check and the write, so it stays off for R2. Object counts grow with each pull; the cost note records the count and a compaction job is deferred.
