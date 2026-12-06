"""Tests for the pipeline run log."""
import pandas as pd

from ingestion.run_log import append_run_log


def test_append_run_log_keeps_earlier_rows(tmp_path):
    target = tmp_path / "ops" / "pipeline_run_log.parquet"

    append_run_log([{"endpoint": "insider-transactions", "status": "ok"}], target)
    append_run_log([{"endpoint": "prices", "status": "skipped"}], target)

    frame = pd.read_parquet(target)

    assert list(frame["status"]) == ["ok", "skipped"]
