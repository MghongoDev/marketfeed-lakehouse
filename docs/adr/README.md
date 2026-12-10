# Architecture decisions

The project records decisions that are costly to reverse. Each record states the context, the choice and what the choice costs.

| Record | Decision | Status |
| --- | --- | --- |
| [0001 Airflow 3 DAG API](0001-airflow-3-dag-api.md) | Use the Airflow 3 DAG API and check DAG imports in CI | Accepted |
| [0002 Land bronze files once](0002-write-once-bronze.md) | Store bronze objects through `put_if_absent` on local files and S3 | Accepted |
| [0003 RustFS for local S3 testing](0003-rustfs-local-store.md) | Replace MinIO with pinned RustFS and smoke-test S3 calls in CI | Accepted |
| [0004 Skip on Equibles budget exhaustion](0004-equibles-budget-skip.md) | Record a budget stop as a skipped task, not a failure | Accepted |
| [0005 Build silver from the latest complete Equibles pull](0005-authoritative-equibles-snapshot.md) | Keep one complete pull per ticker and preserve the first filing date | Accepted |
| [0006 Streamlit dashboard on Vercel containers](0006-vercel-container-runtime.md) | Run the Streamlit app as a Vercel container function, with a session cap | Accepted |

Write a new record when a choice changes. Keep the old record and mark it superseded.
