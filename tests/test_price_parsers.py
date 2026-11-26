from decimal import Decimal

import httpx
import pytest

from src.parsers import CSFloatParser, LisSkinsParser, MarketPrice, PriceParser, SteamParser

ITEM_NAME = "AK-47 | Redline (Field-Tested)"
QUOTED_ITEM_NAME = "AK-47%20%7C%20Redline%20%28Field-Tested%29"


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


class TestPriceParserBase:
    def test_market_price_defaults_to_usd(self):
        price = MarketPrice(
            source="steam",
            item_name=ITEM_NAME,
            price=Decimal("10.00"),
            url="https://example.com/item",
        )

        assert price.currency == "USD"

    def test_abstract_parser_cannot_be_instantiated(self):
        with pytest.raises(TypeError):
            PriceParser(object())  # type: ignore[abstract]


class TestSteamParser:
    async def test_returns_price_for_successful_response(self):
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.params["appid"] == "730"
            assert request.url.params["currency"] == "1"
            assert request.url.params["market_hash_name"] == ITEM_NAME
            return httpx.Response(
                200,
                json={"success": True, "lowest_price": "$12.34"},
            )

        async with _client(handler) as client:
            result = await SteamParser(client).get_price(ITEM_NAME)

        assert result is not None
        assert result.source == "steam"
        assert result.item_name == ITEM_NAME
        assert result.price == Decimal("12.34")
        assert result.currency == "USD"
        assert result.url == f"https://steamcommunity.com/market/listings/730/{QUOTED_ITEM_NAME}"

    async def test_parses_decimal_comma(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"success": True, "lowest_price": "$12,34"},
            )

        async with _client(handler) as client:
            result = await SteamParser(client).get_price(ITEM_NAME)

        assert result is not None
        assert result.price == Decimal("12.34")

    @pytest.mark.parametrize(
        "payload",
        [
            {"success": False},
            {"success": True},
            {"success": True, "lowest_price": None},
        ],
    )
    async def test_returns_none_when_price_is_absent(self, payload):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=payload)

        async with _client(handler) as client:
            result = await SteamParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_http_error(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(429)

        async with _client(handler) as client:
            result = await SteamParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_invalid_price(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"success": True, "lowest_price": "$not-a-price"},
            )

        async with _client(handler) as client:
            result = await SteamParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_network_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection failed", request=request)

        async with _client(handler) as client:
            result = await SteamParser(client).get_price(ITEM_NAME)

        assert result is None


class TestLisSkinsParser:
    async def test_returns_first_matching_item(self):
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.params["game_identifier"] == "csgo"
            assert request.url.params["query"] == ITEM_NAME
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"name": "Another item", "prepared_sale_price": 1},
                        {
                            "name": ITEM_NAME,
                            "prepared_sale_price": 12.5,
                            "url": "ak-47-redline-field-tested",
                        },
                    ]
                },
            )

        async with _client(handler) as client:
            result = await LisSkinsParser(client).get_price(ITEM_NAME)

        assert result is not None
        assert result.source == "lis_skins"
        assert result.item_name == ITEM_NAME
        assert result.price == Decimal("12.5")
        assert result.url == (
            "https://lis-skins.com/market/csgo/ak-47-redline-field-tested"
        )

    async def test_builds_search_url_when_slug_is_missing(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"name": ITEM_NAME, "prepared_sale_price": 12.5},
                    ]
                },
            )

        async with _client(handler) as client:
            result = await LisSkinsParser(client).get_price(ITEM_NAME)

        assert result is not None
        assert result.url == (
            f"https://lis-skins.com/market/csgo/?query={QUOTED_ITEM_NAME}"
        )

    async def test_skips_items_without_price(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"name": ITEM_NAME, "prepared_sale_price": None},
                        {
                            "name": ITEM_NAME,
                            "prepared_sale_price": 7.25,
                            "url": "slug",
                        },
                    ]
                },
            )

        async with _client(handler) as client:
            result = await LisSkinsParser(client).get_price(ITEM_NAME)

        assert result is not None
        assert result.price == Decimal("7.25")

    @pytest.mark.parametrize(
        "payload",
        [{}, {"data": []}, {"data": [{"name": "Other", "prepared_sale_price": 1}]}],
    )
    async def test_returns_none_when_item_is_absent(self, payload):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=payload)

        async with _client(handler) as client:
            result = await LisSkinsParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_http_error(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(500)

        async with _client(handler) as client:
            result = await LisSkinsParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_invalid_json(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"not-json")

        async with _client(handler) as client:
            result = await LisSkinsParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_network_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timeout", request=request)

        async with _client(handler) as client:
            result = await LisSkinsParser(client).get_price(ITEM_NAME)

        assert result is None


class TestCSFloatParser:
    async def test_returns_price_with_currency(self):
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.params["item"] == ITEM_NAME
            return httpx.Response(
                200,
                json={"highest_bid": 9.99, "currency": "EUR"},
            )

        async with _client(handler) as client:
            result = await CSFloatParser(client).get_price(ITEM_NAME)

        assert result is not None
        assert result.source == "csfloat"
        assert result.item_name == ITEM_NAME
        assert result.price == Decimal("9.99")
        assert result.currency == "EUR"
        assert result.url == (
            f"https://csfloat.com/search?market_hash_name={QUOTED_ITEM_NAME}"
        )

    async def test_defaults_currency_to_usd(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"highest_bid": 9.99})

        async with _client(handler) as client:
            result = await CSFloatParser(client).get_price(ITEM_NAME)

        assert result is not None
        assert result.currency == "USD"

    @pytest.mark.parametrize("payload", [{}, {"highest_bid": None}])
    async def test_returns_none_when_price_is_absent(self, payload):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=payload)

        async with _client(handler) as client:
            result = await CSFloatParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_http_error(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(404)

        async with _client(handler) as client:
            result = await CSFloatParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_invalid_json(self):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"<html></html>")

        async with _client(handler) as client:
            result = await CSFloatParser(client).get_price(ITEM_NAME)

        assert result is None

    async def test_returns_none_on_network_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection failed", request=request)

        async with _client(handler) as client:
            result = await CSFloatParser(client).get_price(ITEM_NAME)

        assert result is None
