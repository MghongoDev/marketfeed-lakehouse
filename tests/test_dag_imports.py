"""DAG import checks for the pinned Airflow version."""
import pytest

pytest.importorskip("airflow")

from pathlib import Path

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
