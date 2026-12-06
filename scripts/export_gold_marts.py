#!/usr/bin/env python
"""Export gold marts to Parquet so the dashboard never opens DuckDB for writing."""
import argparse
import os
import shutil
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = PROJECT_ROOT / "data" / "marketfeed.duckdb"
DEFAULT_OUT = PROJECT_ROOT / "data" / "serve"
DEFAULT_RUN_LOG = PROJECT_ROOT / "data" / "ops" / "pipeline_run_log.parquet"
MARTS = [
    "insider_activity_by_ticker",
    "price_vs_insider_activity",
    "insider_macro_context",
]


def export(db_path, out_dir, run_log=None):
    db_path = Path(db_path)
    out_dir = Path(out_dir)
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB database not found: {db_path}")
    out_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        for mart in MARTS:
            target = out_dir / f"{mart}.parquet"
            con.execute(
                f"COPY (SELECT * FROM main_gold.{mart}) "
                f"TO '{target.as_posix()}' (FORMAT PARQUET)"
            )
            print(f"wrote {target}")
    finally:
        con.close()

    run_log = Path(run_log or DEFAULT_RUN_LOG)
    if run_log.exists():
        shutil.copyfile(run_log, out_dir / "pipeline_run_log.parquet")
        print(f"wrote {out_dir / 'pipeline_run_log.parquet'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.getenv("DUCKDB_PATH", DEFAULT_DB))
    parser.add_argument("--out", default=os.getenv("SERVE_DIR", DEFAULT_OUT))
    parser.add_argument("--run-log", default=os.getenv("RUN_LOG_PATH", DEFAULT_RUN_LOG))
    args = parser.parse_args()
    export(args.db, args.out, args.run_log)


if __name__ == "__main__":
    main()
