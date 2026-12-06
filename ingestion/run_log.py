"""Append pipeline run facts to a Parquet log."""
import os
from pathlib import Path

import pandas as pd


DEFAULT_PATH = "data/ops/pipeline_run_log.parquet"


def log_path(path=None):
    return Path(path or os.getenv("PIPELINE_RUN_LOG", DEFAULT_PATH))


def append_run_log(records, path=None):
    target = log_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(records)
    if target.exists():
        frame = pd.concat([pd.read_parquet(target), frame], ignore_index=True)
    frame.to_parquet(target, index=False)
    return target
