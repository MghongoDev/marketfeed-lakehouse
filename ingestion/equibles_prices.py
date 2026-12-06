"""Land Equibles price and split pages in bronze."""
import argparse
import json
from datetime import date, datetime, timezone

from dotenv import load_dotenv

from ingestion.equibles import (
    EquiblesClient,
    get_api_key,
    price_pages,
    split_pages,
)
from ingestion.equibles_landing import land_page, make_run_id, utc_timestamp
from ingestion.equibles_insider import DEFAULT_TICKERS
from ingestion.object_store import build_store


SPLIT_RUN_ID = make_run_id("splits", "all", "all")


def _pull(client, store, ticker, pages, *, table, endpoint, start, end,
          run_id, ingest_date, fetched_at):
    total_rows = 0
    total_pages = 0
    new_files = 0
    for offset, response in pages:
        total_pages += 1
        payload = response.json()
        total_rows += len(payload.get("data", []))
        _, created = land_page(
            store, client, response,
            table=table,
            endpoint=endpoint,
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
        "pages": total_pages,
        "rows": total_rows,
        "new_files": new_files,
        "rate_limit_remaining": client.remaining,
    }


def pull_prices(client, store, ticker, start, end, ingest_date, limit=500):
    run_id = make_run_id(ticker, start, end)
    pages = price_pages(client, ticker, start, end, limit)
    return _pull(
        client, store, ticker, pages,
        table="equibles_prices_raw",
        endpoint="prices",
        start=start,
        end=end,
        run_id=run_id,
        ingest_date=ingest_date,
        fetched_at=utc_timestamp(),
    )


def pull_splits(client, store, ticker, ingest_date, limit=500):
    pages = split_pages(client, ticker, limit)
    return _pull(
        client, store, ticker, pages,
        table="equibles_splits_raw",
        endpoint="splits",
        start="",
        end="",
        run_id=SPLIT_RUN_ID,
        ingest_date=ingest_date,
        fetched_at=utc_timestamp(),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Land Equibles prices and splits in bronze")
    parser.add_argument("--ticker", nargs="*", default=DEFAULT_TICKERS)
    parser.add_argument("--start", required=True, help="First price date, YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="Last price date, YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--reserve", type=int, default=30)
    parser.add_argument("--splits-only", action="store_true")
    args = parser.parse_args(argv)

    load_dotenv()
    end = args.end or datetime.now(timezone.utc).date().isoformat()
    client = EquiblesClient(get_api_key(), reserve=args.reserve)
    store = build_store()
    ingest_date = date.today().isoformat()

    results = []
    for ticker in args.ticker:
        if not args.splits_only:
            results.append(
                pull_prices(client, store, ticker, args.start, end, ingest_date, args.limit)
            )
        results.append(pull_splits(client, store, ticker, ingest_date, args.limit))

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
