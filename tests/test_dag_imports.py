"""DAG import checks for the pinned Airflow version."""
import importlib.util
import os
import tempfile
from pathlib import Path

import pytest

# Skip only when Airflow is absent. An import error inside Airflow is a
# failure, not a reason to skip.
if importlib.util.find_spec("airflow") is None:
    pytest.skip("Airflow is not installed", allow_module_level=True)

# Airflow reads its config when imported. Give it an empty home so a
# config on the developer's machine cannot change what this test sees.
os.environ["AIRFLOW_HOME"] = tempfile.mkdtemp(prefix="airflow-home-")
os.environ.pop("AIRFLOW_CONFIG", None)

from airflow.dag_processing.dagbag import DagBag


DAG_FOLDER = Path(__file__).resolve().parents[1] / "dags"
EXPECTED_DAGS = {
    "marketfeed_bronze_ingestion",
    "marketfeed_dbt_transformation",
    "marketfeed_equibles_ingestion",
}


def test_dags_import_cleanly():
    bag = DagBag(dag_folder=str(DAG_FOLDER))

    assert bag.import_errors == {}, bag.import_errors
    assert EXPECTED_DAGS.issubset(set(bag.dags)), sorted(bag.dags)
