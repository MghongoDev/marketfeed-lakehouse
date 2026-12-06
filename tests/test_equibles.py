"""Tests for the Equibles API client and pager."""
import pytest
import responses

from ingestion import equibles
from ingestion.equibles import BudgetExhausted, EquiblesClient, insider_pages


BASE = equibles.BASE
ENDPOINT = f"{BASE}/stocks/NVDA/insider-transactions"


def _row(insider_name):
    return {
        "transactionDate": "2026-11-03",
        "filingDate": "2026-11-05",
        "insiderName": insider_name,
        "role": "Officer",
        "transactionType": "Purchase",
        "transactionCode": "P",
        "isOpenMarketTrade": True,
        "isRule10b5One": False,
        "shares": 100,
        "pricePerShare": 12.5,
        "value": 1250.0,
        "sharesOwnedAfter": 1000,
        "securityKind": "Non-derivative",
        "securityTitle": "Common",
        "ownershipForm": "Direct",
    }


def _page(offset, has_more, name):
    return {
        "data": [_row(name)],
        "meta": {"limit": 1, "offset": offset, "count": 1, "hasMore": has_more},
    }


@responses.activate
def test_insider_pages_follows_has_more():
    responses.add(responses.GET, ENDPOINT, json=_page(0, True, "ALPHA"))
    responses.add(responses.GET, ENDPOINT, json=_page(1, False, "BETA"))
    client = EquiblesClient("synthetic-key", reserve=0)

    pages = list(insider_pages(client, "NVDA", "2026-11-01", "2026-11-30", limit=1))

    assert [offset for offset, _ in pages] == [0, 1]
    assert [r.json()["data"][0]["insiderName"] for _, r in pages] == ["ALPHA", "BETA"]
    assert responses.calls[1].request.params["startDate"] == "2026-11-01"


@responses.activate
def test_429_stops_the_client_without_retry():
    responses.add(
        responses.GET, ENDPOINT, status=429,
        headers={"X-RateLimit-Reset": "1796601600", "Retry-After": "60"},
    )
    client = EquiblesClient("synthetic-key", reserve=0)

    with pytest.raises(BudgetExhausted, match="429"):
        client.get("/stocks/NVDA/insider-transactions", limit=1)

    assert len(responses.calls) == 1


@responses.activate
def test_503_is_retried_then_succeeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(equibles.time, "sleep", lambda seconds: sleeps.append(seconds))
    responses.add(responses.GET, ENDPOINT, status=503)
    responses.add(responses.GET, ENDPOINT, json=_page(0, False, "ALPHA"))
    client = EquiblesClient("synthetic-key", reserve=0)

    response = client.get("/stocks/NVDA/insider-transactions", limit=1)

    assert response.status_code == 200
    assert sleeps == [1]
    assert len(responses.calls) == 2


@responses.activate
def test_budget_reserve_stops_a_call_before_it_is_made():
    client = EquiblesClient("synthetic-key", reserve=30)
    client.remaining = 30

    with pytest.raises(BudgetExhausted, match="reserve"):
        client.get("/stocks/NVDA/insider-transactions", limit=1)

    assert len(responses.calls) == 0


@responses.activate
def test_400_is_not_retried():
    responses.add(responses.GET, ENDPOINT, status=400, json={"message": "bad date"})
    responses.add(responses.GET, ENDPOINT, json=_page(0, False, "ALPHA"))
    client = EquiblesClient("synthetic-key", reserve=0)

    with pytest.raises(Exception):
        client.get("/stocks/NVDA/insider-transactions", limit=1)

    assert len(responses.calls) == 1


@responses.activate
def test_page_limit_is_validated_before_a_request():
    client = EquiblesClient("synthetic-key", reserve=0)

    with pytest.raises(ValueError, match="limit"):
        list(insider_pages(client, "NVDA", "2026-11-01", "2026-11-30", limit=501))

    assert len(responses.calls) == 0
