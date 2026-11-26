from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src.parsers.base import MarketPrice
from src.schemas.auth import Token, UserLogin, UserRegister, UserResponse
from src.schemas.items import (
    ItemMarketsUpdate,
    ItemTrackCreate,
    ItemTrackUpdate,
    MarketPriceResponse,
    UserItemResponse,
)


class TestAuthSchemas:
    def test_user_register_accepts_valid_data(self):
        model = UserRegister(username="alice", password="secret123")

        assert model.username == "alice"
        assert model.password == "secret123"

    @pytest.mark.parametrize(
        "payload",
        [
            {"username": "ab", "password": "secret123"},
            {"username": "a" * 65, "password": "secret123"},
            {"username": "alice", "password": "12345"},
            {"username": "alice", "password": "x" * 129},
        ],
    )
    def test_user_register_rejects_invalid_data(self, payload):
        with pytest.raises(ValidationError):
            UserRegister(**payload)

    def test_user_login_has_no_length_constraints(self):
        model = UserLogin(username="a", password="1")

        assert model.username == "a"

    def test_user_response_can_be_built_from_attributes(self):
        source = SimpleNamespace(
            id=1,
            username="alice",
            tg_id=123456789,
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )

        model = UserResponse.model_validate(source)

        assert model.id == 1
        assert model.username == "alice"
        assert model.tg_id == 123456789

    def test_token_type_defaults_to_bearer(self):
        model = Token(access_token="token")

        assert model.token_type == "bearer"


class TestItemSchemas:
    def test_track_create_uses_all_markets_by_default(self):
        model = ItemTrackCreate(
            item_name="AK-47 | Redline (Field-Tested)",
            target_price=Decimal("10.00"),
        )

        assert model.markets == ["steam", "csfloat", "lis_skins"]

    def test_track_create_accepts_string_decimal(self):
        model = ItemTrackCreate(
            item_name="AK-47 | Redline (Field-Tested)",
            target_price="12.50",
            markets=["steam"],
        )

        assert model.target_price == Decimal("12.50")

    @pytest.mark.parametrize(
        "target_price",
        ["0", "-1", "0.001", "10.999"],
    )
    def test_track_create_rejects_invalid_target_price(self, target_price):
        with pytest.raises(ValidationError):
            ItemTrackCreate(item_name="AK-47 | Redline", target_price=target_price)

    def test_track_create_rejects_empty_item_name(self):
        with pytest.raises(ValidationError):
            ItemTrackCreate(item_name="", target_price=Decimal("10.00"))

    def test_track_create_rejects_unknown_market(self):
        with pytest.raises(ValidationError):
            ItemTrackCreate(
                item_name="AK-47 | Redline",
                target_price=Decimal("10.00"),
                markets=["ebay"],
            )

    def test_track_create_rejects_empty_markets(self):
        with pytest.raises(ValidationError):
            ItemTrackCreate(
                item_name="AK-47 | Redline",
                target_price=Decimal("10.00"),
                markets=[],
            )

    def test_track_update_accepts_minimal_positive_price(self):
        model = ItemTrackUpdate(target_price=Decimal("0.01"))

        assert model.target_price == Decimal("0.01")

    @pytest.mark.parametrize("target_price", ["0", "-5", "1.234"])
    def test_track_update_rejects_invalid_price(self, target_price):
        with pytest.raises(ValidationError):
            ItemTrackUpdate(target_price=target_price)

    def test_markets_update_accepts_valid_markets(self):
        model = ItemMarketsUpdate(markets=["steam", "csfloat"])

        assert model.markets == ["steam", "csfloat"]

    def test_markets_update_rejects_empty_list(self):
        with pytest.raises(ValidationError):
            ItemMarketsUpdate(markets=[])

    def test_markets_update_rejects_unknown_market(self):
        with pytest.raises(ValidationError):
            ItemMarketsUpdate(markets=["ebay"])

    def test_user_item_response_serializes_market_prices(self):
        payload = {
            "item_id": 1,
            "item_name": "AK-47 | Redline (Field-Tested)",
            "target_price": Decimal("10.00"),
            "last_notified_price": None,
            "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
            "markets": ["steam", "csfloat"],
        }

        model = UserItemResponse(**payload)

        assert model.target_price == Decimal("10.00")
        assert model.markets == ["steam", "csfloat"]

    def test_market_price_response_defaults_to_usd(self):
        market_price = MarketPrice(
            source="steam",
            item_name="AK-47 | Redline",
            price=Decimal("12.34"),
            url="https://steamcommunity.com/market/listings/730/AK-47",
        )

        model = MarketPriceResponse(**market_price.__dict__)

        assert model.source == "steam"
        assert model.price == Decimal("12.34")
        assert model.currency == "USD"
