"""Equibles REST client with a request budget and page follower."""
import time

import requests

from dotenv import load_dotenv
import os


BASE = "https://api.equibles.com/v1"
_RETRYABLE = {500, 502, 503, 504}


class BudgetExhausted(Exception):
    pass


class EquiblesClient:
    def __init__(self, api_key: str, reserve: int = 30, session=None):
        self.s = session or requests.Session()
        self.s.headers["Authorization"] = f"Bearer {api_key}"
        self.reserve = reserve
        self.remaining = None
        self.limit = None
        self.reset = None

    def get(self, path: str, **params):
        if self.remaining is not None and self.remaining <= self.reserve:
            raise BudgetExhausted(
                f"{self.remaining} requests left, reserve is {self.reserve}"
            )

        response = None
        for attempt in range(4):
            response = self.s.get(f"{BASE}{path}", params=params, timeout=30)
            self._record_budget(response)
            if response.status_code == 429:
                raise BudgetExhausted(
                    f"429 from Equibles, resets at {self.reset or response.headers.get('X-RateLimit-Reset')}"
                )
            if response.status_code in _RETRYABLE:
                time.sleep(2 ** attempt)
                continue
            response.raise_for_status()
            return response

        response.raise_for_status()
        return response

    def _record_budget(self, response):
        remaining = response.headers.get("X-RateLimit-Remaining")
        limit = response.headers.get("X-RateLimit-Limit")
        reset = response.headers.get("X-RateLimit-Reset")
        if remaining is not None:
            self.remaining = int(remaining)
        if limit is not None:
            self.limit = int(limit)
        if reset is not None:
            self.reset = reset


def _pages(client, path, base_params, limit):
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")

    offset = 0
    while True:
        response = client.get(path, **base_params, limit=limit, offset=offset)
        yield offset, response
        body = response.json()
        if not body.get("meta", {}).get("hasMore") or not body.get("data"):
            return
        offset += limit


def insider_pages(client, ticker, start, end, limit=500):
    for label, value in (("ticker", ticker), ("start", start), ("end", end)):
        if not value:
            raise ValueError(f"{label} must not be empty")
    path = f"/stocks/{ticker}/insider-transactions"
    yield from _pages(
        client, path, {"startDate": start, "endDate": end}, limit
    )


def price_pages(client, ticker, start, end, limit=500):
    for label, value in (("ticker", ticker), ("start", start), ("end", end)):
        if not value:
            raise ValueError(f"{label} must not be empty")
    path = f"/stocks/{ticker}/prices"
    yield from _pages(
        client, path, {"startDate": start, "endDate": end}, limit
    )


def split_pages(client, ticker, limit=500):
    if not ticker:
        raise ValueError("ticker must not be empty")
    yield from _pages(client, f"/stocks/{ticker}/splits", {}, limit)


def get_api_key() -> str:
    load_dotenv()
    api_key = os.environ.get("EQUIBLES_API_KEY")
    if not api_key:
        raise ValueError("EQUIBLES_API_KEY environment variable not set")
    return api_key
