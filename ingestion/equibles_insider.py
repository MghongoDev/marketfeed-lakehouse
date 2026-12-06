"""Land Equibles insider pages in bronze. See docs/adr/0002-write-once-bronze.md."""
import argparse
import json
from datetime import date, datetime, timezone

from dotenv import load_dotenv

from ingestion.equibles import EquiblesClient, get_api_key, insider_pages
from ingestion.equibles_landing import land_page, make_run_id, utc_timestamp
from ingestion.object_store import build_store


DEFAULT_TICKERS = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA",
    "TSLA", "META", "AMD", "CRM", "JPM",
]


def pull_insider_pages(client, store, ticker, start, end, ingest_date, limit=500):
    run_id = make_run_id(ticker, start, end)
    fetched_at = utc_timestamp()
    pages = 0
    rows = 0
    new_files = 0

    for offset, response in insider_pages(client, ticker, start, end, limit):
        pages += 1
        payload = response.json()
        rows += len(payload.get("data", []))
        _, created = land_page(
            store, client, response,
            table="equibles_insider_raw",
            endpoint="insider-transactions",
            ticker=ticker,
            start=start,
            end=end,
            offset=offset,
            has_more=payload.get("meta", {}).get("hasMore"),
            run_id=run_id,
            ingest_date=ingest_date,
            fetched_at=fetched_at,
        )
        new_files += int(created)

    return {
        "ticker": ticker,
        "run_id": run_id,
        "pages": pages,
        "rows": rows,
        "new_files": new_files,
        "rate_limit_remaining": client.remaining,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Land Equibles insider pages in bronze")
    parser.add_argument("--ticker", nargs="*", default=DEFAULT_TICKERS)
    parser.add_argument("--start", required=True, help="First transaction date, YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="Last transaction date, YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--reserve", type=int, default=30)
    args = parser.parse_args(argv)

    load_dotenv()
    end = args.end or datetime.now(timezone.utc).date().isoformat()
    client = EquiblesClient(get_api_key(), reserve=args.reserve)
    store = build_store()
    ingest_date = date.today().isoformat()

    results = []
    for ticker in args.ticker:
        results.append(
            pull_insider_pages(
                client, store, ticker, args.start, end, ingest_date, args.limit
            )
        )

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
