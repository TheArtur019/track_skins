import json

import httpx
import pytest

import scripts.fetch_popular_skins as fetch_popular_skins


def search_response(start: int = 0) -> dict[str, object]:
    return {
        "data": {
            "start": start,
            "total_count": 60,
            "results": [],
        }
    }


async def test_fetch_page_retries_rate_limit_with_safe_delay(
    monkeypatch,
):
    requests: list[httpx.Request] = []
    delays: list[float] = []
    responses = [
        httpx.Response(
            429,
            headers={"Retry-After": "7"},
        ),
        httpx.Response(200, json=search_response()),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return responses.pop(0)

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(fetch_popular_skins.asyncio, "sleep", fake_sleep)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch_popular_skins.fetch_page(client, 0)

    assert result == {"total_count": 60, "results": []}
    assert delays == [7.0]
    assert len(requests) == 2
    assert requests[0].url.path == "/market/actions"
    assert requests[0].url.params["q"] == "Search"
    query = json.loads(requests[0].url.params["qp"])
    assert query[0]["appid"] == 730
    assert query[0]["start"] == 0
    assert query[0]["filters"]["Type"] == list(
        fetch_popular_skins.MARKET_TYPE_FILTERS
    )


async def test_fetch_page_stops_when_rate_limit_has_no_retry_after():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(429)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match="429.*Retry-After"):
            await fetch_popular_skins.fetch_page(client, 0)

    assert len(requests) == 1


async def test_fetch_page_uses_start_offset_in_market_query():
    def handler(request: httpx.Request) -> httpx.Response:
        query = json.loads(request.url.params["qp"])
        assert query[0]["start"] == 30
        return httpx.Response(200, json=search_response(start=30))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch_popular_skins.fetch_page(client, 30)

    assert result == {"total_count": 60, "results": []}


def test_build_record_accepts_rarity_prefixed_market_item_type():
    result = {
        "asset_description": {
            "type": "Covert Sniper Rifle",
            "market_hash_name": "AWP | Printstream (Field-Tested)",
            "name_color": "eb4b4b",
            "icon_url": "icon",
        },
        "cSellOrders": 100,
    }

    record = fetch_popular_skins.build_record(result)

    assert record is not None
    assert record["market_hash_name"] == "AWP | Printstream (Field-Tested)"
    assert record["weapon"] == "AWP"


async def test_fetch_popular_paginates_until_requested_limit(monkeypatch):
    starts: list[int] = []

    async def fake_fetch_page(_client: httpx.AsyncClient, start: int) -> dict:
        starts.append(start)
        results = [
            {
                "asset_description": {
                    "type": "Classified Rifle",
                    "market_hash_name": f"AK-47 | Skin {index} (Field-Tested)",
                }
            }
            for index in range(start, start + 30)
        ]
        return {"total_count": 900, "results": results}

    monkeypatch.setattr(fetch_popular_skins, "fetch_page", fake_fetch_page)

    items = await fetch_popular_skins.fetch_popular(
        limit=300,
        delay=0,
        max_pages=20,
    )

    assert starts == list(range(0, 300, 30))
    assert len(items) == 300
    assert items[0]["popularity_rank"] == 1
    assert items[-1]["popularity_rank"] == 300
