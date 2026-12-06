# ADR-0003: Use RustFS for local S3 testing

## Status

Accepted, 2026-12-06

## Context

The Compose file used `minio/minio:latest`. The MinIO community edition was archived in April 2026, and the floating tag gives no repeatable local or CI environment. The bronze layer needs an S3-compatible server that behaves like R2 for the calls we make: create bucket, conditional put, list, get, delete and multipart upload.

## Decision

Run `rustfs/rustfs:1.0.7`, pinned, on the same ports MinIO used. Keep credentials in environment variables with example defaults. Add `scripts/check_object_store.py` to test all six calls, including the HTTP 412 from a second conditional put. CI runs that script against a RustFS service container on every commit. Use the same `boto3` code path for RustFS and R2, and create the R2 bucket with `cloudflare_r2_bucket`. The R2 access token is created in the dashboard and stays out of state and git.

## Consequences

CI can fail when a new image tag breaks conditional put, before an ingestion run finds the problem. Bumping the tag means running the smoke script again. R2 has no versioning, so write-once depends on the conditional put; the head-then-put fallback stays off there. Many small files raise R2 Class A request counts, so the cost note tracks object counts.
