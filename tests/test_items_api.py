from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

import src.api.items as items_api
from src.database.models import Item, PriceHistory, UserItem, UserItemMarket
from src.parsers.base import MarketPrice
from src.services.auth_service import create_access_token

ITEM_NAME = "AK-47 | Redline (Field-Tested)"


def _headers_for(user) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


class TestTrackItem:
    async def test_track_creates_item_subscription_and_markets(
        self, client, auth_headers, session_factory
    ):
        response = await client.post(
            "/items/track",
            headers=auth_headers,
            json={
                "item_name": ITEM_NAME,
                "target_price": "42.50",
                "markets": ["steam", "csfloat"],
            },
        )

        assert response.status_code == 201
        body = response.json()
        assert body["item_name"] == ITEM_NAME
        assert Decimal(str(body["target_price"])) == Decimal("42.50")
        assert body["last_notified_price"] is None
        assert set(body["markets"]) == {"steam", "csfloat"}

        async with session_factory() as session:
            item = (
                await session.execute(select(Item).where(Item.item_name == ITEM_NAME))
            ).scalar_one()
            subscription = (
                await session.execute(
                    select(UserItem).where(UserItem.item_id == item.id)
                )
            ).scalar_one()
            markets = set(
                (
                    await session.execute(
                        select(UserItemMarket.source).where(
                            UserItemMarket.item_id == item.id
                        )
                    )
                ).scalars()
            )

        assert Decimal(str(subscription.target_price)) == Decimal("42.50")
        assert markets == {"steam", "csfloat"}
        assert item.next_price_check_at is not None

    async def test_track_uses_all_markets_by_default(self, client, auth_headers):
        response = await client.post(
            "/items/track",
            headers=auth_headers,
            json={"item_name": ITEM_NAME, "target_price": "10.00"},
        )

        assert response.status_code == 201
        assert set(response.json()["markets"]) == {"steam", "csfloat", "lis_skins"}

    async def test_duplicate_tracking_returns_400(self, client, auth_headers):
        payload = {"item_name": ITEM_NAME, "target_price": "10.00"}
        first = await client.post("/items/track", headers=auth_headers, json=payload)
        second = await client.post("/items/track", headers=auth_headers, json=payload)

        assert first.status_code == 201
        assert second.status_code == 400
        assert second.json()["detail"] == "Этот скин уже отслеживается"

    async def test_duplicate_markets_return_422(self, client, auth_headers):
        response = await client.post(
            "/items/track",
            headers=auth_headers,
            json={
                "item_name": ITEM_NAME,
                "target_price": "10.00",
                "markets": ["steam", "steam"],
            },
        )

        assert response.status_code == 422
        assert response.json()["detail"] == "Площадки не должны повторяться"

    async def test_unknown_market_returns_422(self, client, auth_headers):
        response = await client.post(
            "/items/track",
            headers=auth_headers,
            json={
                "item_name": ITEM_NAME,
                "target_price": "10.00",
                "markets": ["ebay"],
            },
        )

        assert response.status_code == 422

    async def test_invalid_target_price_returns_422(self, client, auth_headers):
        response = await client.post(
            "/items/track",
            headers=auth_headers,
            json={"item_name": ITEM_NAME, "target_price": "0"},
        )

        assert response.status_code == 422

    async def test_track_requires_authorization(self, client):
        response = await client.post(
            "/items/track",
            json={"item_name": ITEM_NAME, "target_price": "10.00"},
        )

        assert response.status_code == 401

    async def test_two_users_share_one_item(
        self, client, user, auth_headers, make_user, session_factory
    ):
        bob = await make_user("bob")
        payload = {"item_name": ITEM_NAME, "target_price": "10.00"}

        alice_response = await client.post(
            "/items/track", headers=auth_headers, json=payload
        )
        bob_response = await client.post(
            "/items/track", headers=_headers_for(bob), json=payload
        )

        assert alice_response.status_code == 201
        assert bob_response.status_code == 201
        assert alice_response.json()["item_id"] == bob_response.json()["item_id"]

        async with session_factory() as session:
            items_count = (
                await session.execute(
                    select(func.count()).select_from(Item).where(
                        Item.item_name == ITEM_NAME
                    )
                )
            ).scalar_one()
            subscriptions_count = (
                await session.execute(
                    select(func.count()).select_from(UserItem).where(
                        UserItem.item_id == alice_response.json()["item_id"]
                    )
                )
            ).scalar_one()

        assert items_count == 1
        assert subscriptions_count == 2


class TestListItems:
    async def test_returns_only_current_users_items(
        self, client, auth_headers, user, make_user, make_tracked_item
    ):
        first = await make_tracked_item(
            user,
            item_name="AK-47 | Redline (Field-Tested)",
            markets=("steam", "csfloat"),
        )
        second = await make_tracked_item(
            user,
            item_name="AWP | Asiimov (Field-Tested)",
            markets=("lis_skins",),
        )
        bob = await make_user("bob")
        await make_tracked_item(
            bob,
            item_name="M4A4 | Howl (Minimal Wear)",
            markets=("steam",),
        )

        response = await client.get("/items", headers=auth_headers)

        assert response.status_code == 200
        items = {item["item_id"]: item for item in response.json()}
        assert set(items) == {first.id, second.id}
        assert set(items[first.id]["markets"]) == {"steam", "csfloat"}
        assert set(items[second.id]["markets"]) == {"lis_skins"}

    async def test_returns_latest_background_prices(
        self, client, auth_headers, user, make_tracked_item, session_factory
    ):
        item = await make_tracked_item(user)
        checked_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        async with session_factory() as session:
            session.add_all(
                [
                    PriceHistory(
                        item_id=item.id,
                        source="steam",
                        price=Decimal("12.00"),
                        item_url="https://steamcommunity.com/old",
                        recorded_at=checked_at,
                    ),
                    PriceHistory(
                        item_id=item.id,
                        source="steam",
                        price=Decimal("10.00"),
                        item_url="https://steamcommunity.com/latest",
                        recorded_at=checked_at + timedelta(minutes=2),
                    ),
                    PriceHistory(
                        item_id=item.id,
                        source="csfloat",
                        price=Decimal("11.00"),
                        item_url="https://csfloat.com/latest",
                        recorded_at=checked_at + timedelta(minutes=1),
                    ),
                ]
            )
            await session.commit()

        response = await client.get("/items", headers=auth_headers)

        assert response.status_code == 200
        result = response.json()[0]
        prices = {price["source"]: price for price in result["latest_prices"]}
        assert set(prices) == {"steam", "csfloat"}
        assert prices["steam"]["price"] == "10.00"
        assert prices["steam"]["url"] == "https://steamcommunity.com/latest"
        assert result["prices_checked_at"] == "2026-01-01T00:02:00"

    async def test_returns_empty_list_without_tracked_items(self, client, auth_headers):
        response = await client.get("/items", headers=auth_headers)

        assert response.status_code == 200
        assert response.json() == []

    async def test_requires_authorization(self, client):
        response = await client.get("/items")

        assert response.status_code == 401


class TestDeleteItem:
    async def test_deletes_subscription_and_markets(
        self, client, auth_headers, user, make_tracked_item, session_factory
    ):
        item = await make_tracked_item(
            user,
            markets=("steam", "csfloat"),
        )

        response = await client.delete(f"/items/{item.id}", headers=auth_headers)

        assert response.status_code == 204
        assert response.content == b""

        async with session_factory() as session:
            subscription = (
                await session.execute(
                    select(UserItem).where(UserItem.item_id == item.id)
                )
            ).scalar_one_or_none()
            markets_count = (
                await session.execute(
                    select(func.count()).select_from(UserItemMarket).where(
                        UserItemMarket.item_id == item.id
                    )
                )
            ).scalar_one()

        assert subscription is None
        assert markets_count == 0

    async def test_returns_404_for_unknown_item(self, client, auth_headers):
        response = await client.delete("/items/999999", headers=auth_headers)

        assert response.status_code == 404
        assert response.json()["detail"] == "Скин не найден"

    async def test_cannot_delete_another_users_item(
        self, client, auth_headers, make_user, make_tracked_item
    ):
        bob = await make_user("bob")
        item = await make_tracked_item(bob, item_name="AWP | Asiimov (Field-Tested)")

        response = await client.delete(f"/items/{item.id}", headers=auth_headers)

        assert response.status_code == 404


class TestUpdateTargetPrice:
    async def test_updates_target_price(
        self, client, auth_headers, user, make_tracked_item, session_factory
    ):
        item = await make_tracked_item(user, target_price="10.00")

        response = await client.patch(
            f"/items/{item.id}",
            headers=auth_headers,
            json={"target_price": "5.50"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["item_id"] == item.id
        assert Decimal(str(body["target_price"])) == Decimal("5.50")

        async with session_factory() as session:
            subscription = (
                await session.execute(
                    select(UserItem).where(UserItem.item_id == item.id)
                )
            ).scalar_one()
        assert Decimal(str(subscription.target_price)) == Decimal("5.50")

    async def test_returns_404_for_unknown_item(self, client, auth_headers):
        response = await client.patch(
            "/items/999999",
            headers=auth_headers,
            json={"target_price": "5.50"},
        )

        assert response.status_code == 404
        assert response.json()["detail"] == "Предмет не найден"

    async def test_cannot_update_another_users_item(
        self, client, auth_headers, make_user, make_tracked_item
    ):
        bob = await make_user("bob")
        item = await make_tracked_item(bob, item_name="AWP | Asiimov (Field-Tested)")

        response = await client.patch(
            f"/items/{item.id}",
            headers=auth_headers,
            json={"target_price": "5.50"},
        )

        assert response.status_code == 404

    async def test_rejects_invalid_target_price(
        self, client, auth_headers, user, make_tracked_item
    ):
        item = await make_tracked_item(user)

        response = await client.patch(
            f"/items/{item.id}",
            headers=auth_headers,
            json={"target_price": "0"},
        )

        assert response.status_code == 422


class TestUpdateMarkets:
    async def test_replaces_markets(
        self, client, auth_headers, user, make_tracked_item, session_factory
    ):
        item = await make_tracked_item(user, markets=("steam", "csfloat"))

        response = await client.patch(
            f"/items/{item.id}/markets",
            headers=auth_headers,
            json={"markets": ["lis_skins"]},
        )

        assert response.status_code == 200
        assert response.json() == {"item_id": item.id, "markets": ["lis_skins"]}

        async with session_factory() as session:
            markets = set(
                (
                    await session.execute(
                        select(UserItemMarket.source).where(
                            UserItemMarket.item_id == item.id
                        )
                    )
                ).scalars()
            )
        assert markets == {"lis_skins"}

    async def test_rejects_duplicate_markets(
        self, client, auth_headers, user, make_tracked_item
    ):
        item = await make_tracked_item(user)

        response = await client.patch(
            f"/items/{item.id}/markets",
            headers=auth_headers,
            json={"markets": ["steam", "steam"]},
        )

        assert response.status_code == 422
        assert response.json()["detail"] == "Площадки не должны повторяться"

    async def test_rejects_empty_markets(
        self, client, auth_headers, user, make_tracked_item
    ):
        item = await make_tracked_item(user)

        response = await client.patch(
            f"/items/{item.id}/markets",
            headers=auth_headers,
            json={"markets": []},
        )

        assert response.status_code == 422

    async def test_returns_404_for_unknown_item(self, client, auth_headers):
        response = await client.patch(
            "/items/999999/markets",
            headers=auth_headers,
            json={"markets": ["steam"]},
        )

        assert response.status_code == 404

    async def test_cannot_update_another_users_item(
        self, client, auth_headers, make_user, make_tracked_item
    ):
        bob = await make_user("bob")
        item = await make_tracked_item(bob, item_name="AWP | Asiimov (Field-Tested)")

        response = await client.patch(
            f"/items/{item.id}/markets",
            headers=auth_headers,
            json={"markets": ["steam"]},
        )

        assert response.status_code == 404


class TestItemPrices:
    async def test_returns_prices_from_service(
        self,
        client,
        auth_headers,
        user,
        make_tracked_item,
        monkeypatch,
        app_http_client,
    ):
        item = await make_tracked_item(user, item_name=ITEM_NAME)
        calls: list[tuple[str, object]] = []

        async def fake_get_prices(item_name: str, http_client):
            calls.append((item_name, http_client))
            return [
                MarketPrice(
                    source="steam",
                    item_name=item_name,
                    price=Decimal("10.50"),
                    url="https://steamcommunity.com/market/listings/730/item",
                ),
                MarketPrice(
                    source="csfloat",
                    item_name=item_name,
                    price=Decimal("9.99"),
                    url="https://csfloat.com/item",
                    currency="EUR",
                ),
            ]

        monkeypatch.setattr(items_api, "price_service", fake_get_prices)

        response = await client.get(
            f"/items/{item.id}/prices", headers=auth_headers
        )

        assert response.status_code == 200
        prices = response.json()
        assert [price["source"] for price in prices] == ["steam", "csfloat"]
        assert Decimal(str(prices[0]["price"])) == Decimal("10.50")
        assert prices[0]["currency"] == "USD"
        assert prices[1]["currency"] == "EUR"
        assert calls == [(ITEM_NAME, app_http_client)]

    async def test_returns_404_when_item_does_not_exist(self, client, auth_headers):
        response = await client.get("/items/999999/prices", headers=auth_headers)

        assert response.status_code == 404
        assert response.json()["detail"] == "Предмет не найден"

    async def test_returns_404_when_no_market_has_price(
        self, client, auth_headers, user, make_tracked_item, monkeypatch
    ):
        item = await make_tracked_item(user, item_name=ITEM_NAME)

        async def fake_get_prices(_item_name: str, _http_client):
            return []

        monkeypatch.setattr(items_api, "price_service", fake_get_prices)

        response = await client.get(
            f"/items/{item.id}/prices", headers=auth_headers
        )

        assert response.status_code == 404
        assert response.json()["detail"] == "Нет цен на площадках"

    async def test_requires_authorization(
        self, client, user, make_tracked_item
    ):
        item = await make_tracked_item(user)

        response = await client.get(f"/items/{item.id}/prices")

        assert response.status_code == 401
