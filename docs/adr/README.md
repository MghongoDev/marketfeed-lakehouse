# Architecture decisions

The project records decisions that are costly to reverse. Each record states the context, the choice and what the choice costs.

| Record | Decision | Status |
| --- | --- | --- |
| [0001 Airflow 3 DAG API](0001-airflow-3-dag-api.md) | Use the Airflow 3 DAG API and check DAG imports in CI | Accepted |
| [0002 Land bronze files once](0002-write-once-bronze.md) | Store bronze objects through `put_if_absent` on local files and S3 | Accepted |

Write a new record when a choice changes. Keep the old record and mark it superseded.
