"""
Data quality checks using Great Expectations.

Implements freshness and volume checks that dbt's column-level tests don't
cover well. These act as quality gates in the pipeline.
"""
import re

import duckdb
from datetime import date
from pathlib import Path


_PARTITION = re.compile(r"ingest_date=(\d{4}-\d{2}-\d{2})")


def check_bronze_freshness(
    bronze_path: str = "data/bronze",
    max_days_stale: int = 3,
    table: str = "daily_prices_raw",
    store=None,
):
    """
    Check that one bronze table is not too stale.

    The store argument lists keys instead of reading local Parquet files. It
    lets the same check run against RustFS and R2.
    """
    if store is None:
        parquet_files = list(Path(bronze_path).glob(f"{table}/**/*.parquet"))
        if not parquet_files:
            raise ValueError(f"No bronze data found in {bronze_path}/{table}")

        con = duckdb.connect()
        result = con.execute(f"""
            SELECT max(cast(ingested_at as date)) as latest_ingest
            FROM read_parquet('{bronze_path}/{table}/**/*.parquet', hive_partitioning=1)
        """).fetchone()
        if result[0] is None:
            raise ValueError("Could not determine latest ingestion date")
        latest = result[0]
    else:
        partitions = [
            _PARTITION.search(key)
            for key in store.list_keys(f"{table}/ingest_date=")
        ]
        dates = [date.fromisoformat(match.group(1)) for match in partitions if match]
        if not dates:
            raise ValueError(f"No bronze data found for {table}")
        latest = max(dates)

    days_stale = (date.today() - latest).days

    if days_stale > max_days_stale:
        raise ValueError(
            f"{table} is {days_stale} days stale (latest: {latest}). "
            f"Maximum allowed: {max_days_stale} days"
        )

    print(f"Freshness OK for {table}: latest ingest {latest} ({days_stale} days old)")
    return True


def check_row_count_within_range(
    db_path: str = "data/marketfeed.duckdb",
    expected_min: int = 2,
    expected_max: int = 20
):
    """
    Check that we have a reasonable number of tickers in the latest data.

    Args:
        db_path: Path to DuckDB database
        expected_min: Minimum expected ticker count
        expected_max: Maximum expected ticker count

    Raises:
        ValueError: If ticker count is outside expected range
    """
    if not Path(db_path).exists():
        raise ValueError(f"Database not found: {db_path}")

    con = duckdb.connect(db_path, read_only=True)
    result = con.execute("""
        SELECT count(distinct ticker) as ticker_count
        FROM main_silver.stg_stock_prices
        WHERE trade_date = (SELECT max(trade_date) FROM main_silver.stg_stock_prices)
    """).fetchone()

    count = result[0]

    if not (expected_min <= count <= expected_max):
        raise ValueError(
            f"Unexpected ticker count for latest date: {count} "
            f"(expected between {expected_min} and {expected_max})"
        )

    print(f"✓ Volume check OK — {count} tickers in latest data")
    return True


def check_no_negative_prices(db_path: str = "data/marketfeed.duckdb"):
    """
    Sanity check: ensure no negative prices in silver layer.

    Args:
        db_path: Path to DuckDB database

    Raises:
        ValueError: If negative prices are found
    """
    if not Path(db_path).exists():
        raise ValueError(f"Database not found: {db_path}")

    con = duckdb.connect(db_path, read_only=True)
    result = con.execute("""
        SELECT count(*) as negative_count
        FROM main_silver.stg_stock_prices
        WHERE close_price < 0 OR open_price < 0 OR high_price < 0 OR low_price < 0
    """).fetchone()

    negative_count = result[0]

    if negative_count > 0:
        raise ValueError(f"Found {negative_count} rows with negative prices!")

    print(f"✓ Price sanity check OK — no negative prices")
    return True


if __name__ == "__main__":
    print("Running data quality checks...")
    try:
        check_bronze_freshness()
        check_row_count_within_range()
        check_no_negative_prices()
        print("\n✓ All quality checks passed!")
    except ValueError as e:
        print(f"\n✗ Quality check failed: {e}")
        exit(1)
