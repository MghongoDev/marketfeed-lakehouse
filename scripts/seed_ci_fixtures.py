"""
Generate sample bronze data fixtures for CI testing.

This creates realistic but minimal Parquet files matching the bronze schema,
so CI can test dbt models without calling live APIs (which would be flaky
and rate-limited).

Fixtures are partitioned under *today's* date by default because the
Great Expectations freshness gate (great_expectations/checks/freshness_check.py)
compares the latest ingest partition against date.today(). A hardcoded date
would make the freshness gate fail in CI.
"""
import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.object_store import LocalStore, build_store, put_frame  # noqa: E402


def create_sample_price_data(
    ingest_date: date | None = None,
    output_root: Path | str = Path("data/bronze"),
    store=None,
):
    """Create sample stock price bronze data."""
    ingest_date = ingest_date or date.today()
    ingest_date_str = ingest_date.isoformat()

    base_date = datetime(2026, 8, 20).date()
    tickers = ["AAPL", "MSFT", "GOOGL"]

    store = store or LocalStore(output_root)

    ingested_at = datetime.combine(ingest_date, datetime.min.time()).isoformat()

    for ticker in tickers:
        # Create realistic time series data
        time_series = {}
        for i in range(10):  # 10 days of data
            trade_date = (base_date + timedelta(days=i)).strftime("%Y-%m-%d")
            base_price = 150.0 + (i * 2)
            time_series[trade_date] = {
                "1. open": str(base_price),
                "2. high": str(base_price + 2),
                "3. low": str(base_price - 2),
                "4. close": str(base_price + 1),
                "5. volume": str(1000000 + i * 10000)
            }

        raw_payload = {
            "Meta Data": {
                "1. Information": "Daily Prices",
                "2. Symbol": ticker
            },
            "Time Series (Daily)": time_series
        }

        df = pd.DataFrame([{
            "ticker": ticker,
            "raw_payload": raw_payload,
            "ingested_at": ingested_at,
            "source": "alpha_vantage",
            "api_function": "TIME_SERIES_DAILY"
        }])

        key = f"daily_prices_raw/ingest_date={ingest_date_str}/{ticker}_test.parquet"
        put_frame(store, key, df)
        print(f"Created {key}")


def create_sample_fred_data(
    ingest_date: date | None = None,
    output_root: Path | str = Path("data/bronze"),
    store=None,
):
    """Create sample FRED macro data."""
    ingest_date = ingest_date or date.today()
    ingest_date_str = ingest_date.isoformat()

    series = {
        "CPIAUCSL": [("2026-01-01", 300.0), ("2026-02-01", 301.0), ("2026-03-01", 302.0)],
        "UNRATE": [("2026-01-01", 3.8), ("2026-02-01", 3.7), ("2026-03-01", 3.9)],
        "FEDFUNDS": [("2026-01-01", 5.25), ("2026-02-01", 5.25), ("2026-03-01", 5.50)],
        "GDP": [("2026-01-01", 27000.0), ("2026-04-01", 27500.0)]
    }

    store = store or LocalStore(output_root)

    ingested_at = datetime.combine(ingest_date, datetime.min.time()).isoformat()

    for series_id, observations in series.items():
        raw_payload = {
            "observations": [
                {"date": obs_date, "value": str(value)}
                for obs_date, value in observations
            ]
        }

        df = pd.DataFrame([{
            "series_id": series_id,
            "raw_payload": raw_payload,
            "ingested_at": ingested_at,
            "source": "fred"
        }])

        key = f"fred_series_raw/ingest_date={ingest_date_str}/{series_id}_test.parquet"
        put_frame(store, key, df)
        print(f"Created {key}")


def _fixture_run_id(ticker, start, end):
    return hashlib.sha1(f"{ticker}|{start}|{end}".encode("utf-8")).hexdigest()[:12]


def _bronze_page(ticker, endpoint, start, end, offset, has_more, payload,
                 run_id, ingest_date, ingested_at, remaining):
    body = json.dumps(payload)
    return {
        "source": "equibles",
        "endpoint": endpoint,
        "ticker": ticker,
        "request_start_date": start,
        "request_end_date": end,
        "request_offset": offset,
        "has_more": has_more,
        "http_status": 200,
        "rate_limit_remaining": remaining,
        "run_id": run_id,
        "ingested_at": ingested_at,
        "payload_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "payload": body,
    }


def _insider_row(ticker, name, code, trade_date, filing_date, price, shares):
    return {
        "transactionDate": trade_date,
        "filingDate": filing_date,
        "insiderName": name,
        "role": "Fixture Role",
        "transactionType": "Purchase" if code == "P" else "Sale",
        "transactionCode": code,
        "isOpenMarketTrade": True,
        "isRule10b5One": False,
        "shares": shares,
        "pricePerShare": price,
        "value": shares * price,
        "sharesOwnedAfter": 1000,
        "securityKind": "Non-derivative",
        "securityTitle": "Common",
        "ownershipForm": "Direct",
    }


def create_sample_equibles_data(
    ingest_date: date | None = None,
    output_root: Path | str = Path("data/bronze"),
    store=None,
):
    """Create synthetic Equibles bronze pages for the insider marts."""
    ingest_date = ingest_date or date.today()
    store = store or LocalStore(output_root)
    partition = f"ingest_date={ingest_date.isoformat()}"
    tickers = ["AAPL", "MSFT", "GOOGL"]
    prices = {"AAPL": 100.0, "MSFT": 110.0, "GOOGL": 120.0}
    first_at = datetime.combine(ingest_date, datetime.min.time()).isoformat()
    later_at = datetime.combine(ingest_date, datetime.min.time()).replace(hour=1).isoformat()

    for ticker in tickers:
        base = prices[ticker]
        buy = _insider_row(
            ticker, f"Fixture Buyer {ticker}", "P",
            "2026-10-05", "2026-10-07", base, 100,
        )
        sell = _insider_row(
            ticker, f"Fixture Seller {ticker}", "S",
            "2026-10-20", "2026-10-22", base + 5, 50,
        )
        corrected = dict(buy, filingDate="2026-10-09")
        # MSFT has a second buyer who files on the same day as the first, so
        # the return mart must fold two trades into one filing event.
        same_day = []
        if ticker == "GOOGL":
            # A stock award: Form 4 code A, not an open-market trade. Silver
            # must accept it and the open-market marts must ignore it.
            grant = _insider_row(
                ticker, "Fixture Director GOOGL", "A",
                "2026-10-05", "2026-10-07", 0.0, 500,
            )
            grant.update(transactionType="Award", isOpenMarketTrade=False)
            same_day = [grant]
        if ticker == "MSFT":
            same_day = [_insider_row(
                ticker, "Fixture Second Buyer MSFT", "P",
                "2026-10-05", "2026-10-07", base, 40,
            )]

        run_a = _fixture_run_id(ticker, "2026-10-01", "2026-10-31")
        run_b = _fixture_run_id(ticker, "2026-10-01", "2026-11-15")
        pages = [
            ("equibles_insider_raw", _bronze_page(
                ticker, "insider-transactions", "2026-10-01", "2026-10-31",
                0, True, {"data": [buy, *same_day], "meta": {"hasMore": True}},
                run_a, partition.split("=")[1], first_at, 9800,
            ), f"{ticker}_{run_a}_000000.parquet"),
            ("equibles_insider_raw", _bronze_page(
                ticker, "insider-transactions", "2026-10-01", "2026-10-31",
                1, False, {"data": [sell], "meta": {"hasMore": False}},
                run_a, partition.split("=")[1], first_at, 9799,
            ), f"{ticker}_{run_a}_000001.parquet"),
            ("equibles_insider_raw", _bronze_page(
                ticker, "insider-transactions", "2026-10-01", "2026-11-15",
                0, False, {"data": [corrected, *same_day, sell], "meta": {"hasMore": False}},
                run_b, partition.split("=")[1], later_at, 9798,
            ), f"{ticker}_{run_b}_000000.parquet"),
        ]

        trade_days = pd.bdate_range("2026-09-01", "2026-11-30")
        price_rows = [
            {
                "date": day.date().isoformat(),
                "open": base,
                "high": base + 2,
                "low": base - 2,
                "close": base + 1,
                "adjustedClose": base + 1 + index * 0.1,
                "volume": 1000000 + index * 100,
            }
            for index, day in enumerate(trade_days)
        ]
        price_run = _fixture_run_id(ticker, "2026-09-01", "2026-11-30")
        pages.append(("equibles_prices_raw", _bronze_page(
            ticker, "prices", "2026-09-01", "2026-11-30", 0, False,
            {"ticker": ticker, "currency": "USD", "data": price_rows,
             "meta": {"hasMore": False}},
            price_run, partition.split("=")[1], first_at, 9797,
        ), f"{ticker}_{price_run}_000000.parquet"))

        split_run = _fixture_run_id("splits", "all", "all")
        adjusted = ticker != "AAPL"
        split_rows = [{
            "effectiveDate": "2026-10-15",
            "numerator": 2,
            "denominator": 1,
            "priceHistoryAdjusted": adjusted,
        }]
        pages.append(("equibles_splits_raw", _bronze_page(
            ticker, "splits", "", "", 0, False,
            {"data": split_rows, "meta": {"hasMore": False}},
            split_run, partition.split("=")[1], first_at, 9796,
        ), f"{ticker}_{split_run}_000000.parquet"))

        for table, record, filename in pages:
            put_frame(store, f"{table}/{partition}/{filename}", pd.DataFrame([record]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate sample bronze data for CI")
    parser.add_argument(
        "--ingest-date",
        type=date.fromisoformat,
        default=None,
        help="Partition date for the fixtures (default: today)",
    )
    parser.add_argument(
        "--output-root",
        default="data/bronze",
        help="Bronze root directory (default: data/bronze)",
    )
    parser.add_argument(
        "--to-store",
        action="store_true",
        help="Write through the store that OBJECT_STORE_PROVIDER selects",
    )
    args = parser.parse_args()
    store = build_store() if args.to_store else LocalStore(args.output_root)

    print("Generating sample bronze data for CI...")
    create_sample_price_data(ingest_date=args.ingest_date, store=store)
    create_sample_fred_data(ingest_date=args.ingest_date, store=store)
    create_sample_equibles_data(ingest_date=args.ingest_date, store=store)
    print("✓ CI fixtures generated successfully")
