from decimal import Decimal
from typing import AsyncIterator

import httpx
import pytest
import pytest_asyncio

import src.services.prices as prices_service
from src.parsers import CSFloatParser, LisSkinsParser, MarketPrice, SteamParser

ITEM_NAME = "AK-47 | Redline (Field-Tested)"


@pytest_asyncio.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


def _price(source: str, value: str) -> MarketPrice:
    return MarketPrice(
        source=source,
        item_name=ITEM_NAME,
        price=Decimal(value),
        url=f"https://example.com/{source}",
    )


def _patch_parsers(monkeypatch, **results: MarketPrice | None) -> None:
    parsers = {
        "steam": SteamParser,
        "lis": LisSkinsParser,
        "csfloat": CSFloatParser,
    }
    for name, parser in parsers.items():
        result = results[name]

        async def fake_get_price(self, item_name: str, _result=result):
            return _result

        monkeypatch.setattr(parser, "get_price", fake_get_price)


async def test_returns_all_successful_prices(monkeypatch, http_client):
    steam = _price("steam", "12.34")
    lis = _price("lis_skins", "10.00")
    csfloat = _price("csfloat", "9.99")
    _patch_parsers(monkeypatch, steam=steam, lis=lis, csfloat=csfloat)

    result = await prices_service.get_prices(ITEM_NAME, http_client)

    assert result == [steam, lis, csfloat]


async def test_filters_out_none_results(monkeypatch, http_client):
    csfloat = _price("csfloat", "9.99")
    _patch_parsers(monkeypatch, steam=None, lis=None, csfloat=csfloat)

    result = await prices_service.get_prices(ITEM_NAME, http_client)

    assert result == [csfloat]


async def test_returns_empty_list_when_no_market_has_price(monkeypatch, http_client):
    _patch_parsers(monkeypatch, steam=None, lis=None, csfloat=None)

    result = await prices_service.get_prices(ITEM_NAME, http_client)

    assert result == []


async def test_passes_item_name_and_client_to_all_parsers(
    monkeypatch, http_client
):
    calls: list[tuple[str, object]] = []

    for parser in (SteamParser, LisSkinsParser, CSFloatParser):
        original_init = parser.__init__

        def fake_init(self, client, _original_init=original_init):
            _original_init(self, client)
            self._test_client = client

        async def fake_get_price(self, item_name: str):
            calls.append((item_name, self._test_client))
            return None

        monkeypatch.setattr(parser, "__init__", fake_init)
        monkeypatch.setattr(parser, "get_price", fake_get_price)

    await prices_service.get_prices(ITEM_NAME, http_client)

    assert calls == [(ITEM_NAME, http_client)] * 3
