# ADR-0001: Use the Airflow 3 DAG API

## Status

Accepted, 2026-12-06

## Context

`requirements.txt` pins `apache-airflow==3.3.1`. Both DAGs used `schedule_interval`, `provide_context` and operators imported from `airflow.operators`. Airflow 3 removed those forms. The local virtual environment held Airflow 2.10.5, so local runs hid the problem. A DagBag test that only checked `import_errors` also missed it: the bag was empty and reported no errors.

## Decision

Import `PythonOperator` and `BashOperator` from `airflow.providers.standard.operators`, use `schedule`, drop `provide_context`, and give both DAGs UTC-aware start dates. A test loads the DAG folder and asserts both DAG ids are present as well as an empty `import_errors` map. CI runs that test under the pinned Airflow version. In Airflow 3.3.1 `DagBag` lives in `airflow.dag_processing.dagbag`, not `airflow.models`. Its constructor takes an explicit `dag_folder` and has no `include_examples` argument, so the test passes only our DAG directory.

## Alternatives considered

Downgrading the pin to Airflow 2 would avoid the migration but would leave the project on a version past its support window. A compatibility shim would keep two APIs alive in one file and make future edits harder to read.

## Consequences

The DAGs no longer import under Airflow 2, so the environment must match the pin. CI installs `requirements.txt` for the DAG job. The import test catches an empty DagBag, not just a raised exception.
