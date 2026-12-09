"""
Alpha Vantage API ingestion module for bronze layer.
Fetches daily stock price data and lands it raw to the bronze layer.
"""
import os
import requests
import pandas as pd
from datetime import datetime, timezone
from ingestion.object_store import build_store, put_frame
from typing import Dict, Any 


def get_api_key() -> str:
    """Get Alpha Vantage API key from environment."""
    api_key = os.environ.get("ALPHA_VANTAGE_API_KEY")
    if not api_key:
        raise ValueError("ALPHA_VANTAGE_API_KEY environment variable not set")
    return api_key


BASE_URL = "https://www.alphavantage.co/query"


def fetch_daily_prices(ticker: str, outputsize: str = "compact") -> Dict[Any, Any]:
    """
    Fetch full daily price history for a ticker. Idempotent — pure API read.

    Args:
        ticker: Stock ticker symbol (e.g., "AAPL")
        outputsize: "compact" (last 100 days) or "full" (full history)

    Returns:
        Raw API response as dict

    Raises:
        ValueError: If API returns error or unexpected response
        requests.RequestException: If HTTP request fails
    """
    api_key = get_api_key()
    params = {
        "function": "TIME_SERIES_DAILY",  # Using free tier endpoint
        "symbol": ticker,
        "outputsize": outputsize,
        "apikey": api_key,
    }

    resp = requests.get(BASE_URL, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    # Check for API errors
    if "Time Series (Daily)" not in data:
        error_msg = data.get("Note") or data.get("Error Message") or data.get("Information") or "Unknown error"
        raise ValueError(f"Unexpected response for {ticker}: {error_msg}")

    return data


def land_to_bronze(ticker: str, raw_response: Dict[Any, Any], store) -> str:
    """
    Land the raw Alpha Vantage response once, partitioned by ingestion date.

    Writes through the ObjectStore, so the same call lands on local files,
    RustFS or R2. Never transform here: bronze is the copy to reprocess from.
    See docs/adr/0002-write-once-bronze.md.

    Returns:
        The object key, relative to the bronze root
    """
    ingest_ts = datetime.now(timezone.utc)
    partition = ingest_ts.strftime("%Y-%m-%d")
    frame = pd.DataFrame([{
        "ticker": ticker,
        "raw_payload": raw_response,
        "ingested_at": ingest_ts.isoformat(),
        "source": "alpha_vantage",
        "api_function": "TIME_SERIES_DAILY",
    }])
    key = (
        f"daily_prices_raw/ingest_date={partition}/"
        f"{ticker}_{ingest_ts.strftime('%H%M%S')}.parquet"
    )
    put_frame(store, key, frame)
    return key


if __name__ == "__main__":
    # Example usage: ingest a few tickers (limited to avoid rate limits on free tier)
    from dotenv import load_dotenv
    import time
    load_dotenv()
    store = build_store()

    TICKERS = ["AAPL", "MSFT", "GOOGL"]  # Reduced for free tier rate limits

    for ticker in TICKERS:
        try:
            print(f"Fetching {ticker}...")
            data = fetch_daily_prices(ticker)
            output_path = land_to_bronze(ticker, data, store)
            print(f"✓ Landed {ticker} to {output_path}")
        except Exception as e:
            print(f"✗ Failed to ingest {ticker}: {e}")
