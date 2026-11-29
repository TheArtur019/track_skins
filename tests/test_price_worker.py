import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

import src.services.price_worker as price_worker
from src.database.models import Item, PriceHistory, User, UserItem, UserItemMarket
from src.parsers.base import MarketPrice

ITEM_NAME = "AK-47 | Redline (Field-Tested)"


class FakeBot:
    def __init__(self) -> None:
        self.messages = []

    async def send_message(self, chat_id, text, reply_markup=None) -> None:
        self.messages.append(
            SimpleNamespace(
                chat_id=chat_id,
                text=text,
                reply_markup=reply_markup,
            )
        )


async def _create_tracking(
    session_factory,
    *,
    username: str = "alice",
    tg_id: int | None = 111,
    item_name: str = ITEM_NAME,
    target_price: str = "100.00",
    markets: tuple[str, ...] = ("steam",),
    next_price_check_at: datetime | None = None,
    last_notified_price: str | None = None,
) -> tuple[int, int]:
    async with session_factory() as session:
        user = User(username=username, hashed_password="not-used", tg_id=tg_id)
        session.add(user)
        await session.flush()

        existing_item = await session.execute(
            select(Item).where(Item.item_name == item_name)
        )
        item = existing_item.scalar_one_or_none()
        if item is None:
            item = Item(
                item_name=item_name,
                next_price_check_at=next_price_check_at,
            )
            session.add(item)
            await session.flush()
        elif next_price_check_at is not None:
            item.next_price_check_at = next_price_check_at

        session.add(
            UserItem(
                user_id=user.id,
                item_id=item.id,
                target_price=Decimal(target_price),
                last_notified_price=(
                    Decimal(last_notified_price)
                    if last_notified_price is not None
                    else None
                ),
            )
        )
        session.add_all(
            UserItemMarket(user_id=user.id, item_id=item.id, source=source)
            for source in markets
        )
        await session.commit()
        return user.id, item.id


def _due_at() -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=1)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


async def _history(session_factory, item_id: int) -> list[PriceHistory]:
    async with session_factory() as session:
        result = await session.execute(
            select(PriceHistory).where(PriceHistory.item_id == item_id)
        )
        return list(result.scalars())


async def _subscription(
    session_factory, user_id: int, item_id: int
) -> UserItem:
    async with session_factory() as session:
        result = await session.execute(
            select(UserItem).where(
                UserItem.user_id == user_id,
                UserItem.item_id == item_id,
            )
        )
        return result.scalar_one()


async def test_worker_notifies_saves_history_and_reschedules(
    session_factory, monkeypatch
):
    user_id, item_id = await _create_tracking(
        session_factory,
        target_price="100.00",
        markets=("steam", "csfloat"),
        next_price_check_at=_due_at(),
    )

    async def fake_get_prices(item_name: str, client):
        assert item_name == ITEM_NAME
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("95.00"),
                url="https://steamcommunity.com/market/listings/730/item",
            ),
            MarketPrice(
                source="csfloat",
                item_name=item_name,
                price=Decimal("90.00"),
                url="https://csfloat.com/search?market_hash_name=AK-47 Redline",
            ),
            MarketPrice(
                source="lis_skins",
                item_name=item_name,
                price=Decimal("5.00"),
                url="https://lis-skins.com/item",
            ),
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    assert len(bot.messages) == 1
    message = bot.messages[0]
    assert message.chat_id == 111
    assert ITEM_NAME in message.text
    assert "90.00" in message.text
    assert "csfloat" in message.text
    button = message.reply_markup.inline_keyboard[0][0]
    assert button.text == "КУПИТЬ"
    assert button.url == (
        "https://csfloat.com/search?market_hash_name=AK-47%20Redline"
    )
    stop_button = message.reply_markup.inline_keyboard[1][0]
    assert stop_button.text == "Перестать отслеживать"
    assert stop_button.callback_data == f"stop_tracking:{item_id}"

    history = await _history(session_factory, item_id)
    assert {(entry.source, Decimal(str(entry.price))) for entry in history} == {
        ("steam", Decimal("95.00")),
        ("csfloat", Decimal("90.00")),
        ("lis_skins", Decimal("5.00")),
    }

    subscription = await _subscription(session_factory, user_id, item_id)
    assert Decimal(str(subscription.last_notified_price)) == Decimal("90.00")

    async with session_factory() as session:
        item = await session.get(Item, item_id)
        assert item is not None
        assert item.next_price_check_at is not None
        assert _as_utc(item.next_price_check_at) > datetime.now(timezone.utc)


async def test_worker_does_not_notify_when_price_is_above_target(
    session_factory, monkeypatch
):
    user_id, item_id = await _create_tracking(
        session_factory,
        target_price="50.00",
        next_price_check_at=_due_at(),
    )

    async def fake_get_prices(item_name: str, client):
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("95.00"),
                url="https://steamcommunity.com/item",
            )
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    assert bot.messages == []
    subscription = await _subscription(session_factory, user_id, item_id)
    assert subscription.last_notified_price is None
    assert len(await _history(session_factory, item_id)) == 1


async def test_worker_notifies_when_price_equals_target(
    session_factory, monkeypatch
):
    user_id, item_id = await _create_tracking(
        session_factory,
        target_price="90.00",
        next_price_check_at=_due_at(),
    )

    async def fake_get_prices(item_name: str, client):
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("90.00"),
                url="https://steamcommunity.com/item",
            )
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    assert len(bot.messages) == 1
    subscription = await _subscription(session_factory, user_id, item_id)
    assert Decimal(str(subscription.last_notified_price)) == Decimal("90.00")


async def test_worker_does_not_repeat_same_notification(
    session_factory, monkeypatch
):
    user_id, item_id = await _create_tracking(
        session_factory,
        target_price="100.00",
        last_notified_price="90.00",
        next_price_check_at=_due_at(),
    )

    async def fake_get_prices(item_name: str, client):
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("90.00"),
                url="https://steamcommunity.com/item",
            )
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    assert bot.messages == []
    subscription = await _subscription(session_factory, user_id, item_id)
    assert Decimal(str(subscription.last_notified_price)) == Decimal("90.00")
    assert len(await _history(session_factory, item_id)) == 1


async def test_worker_skips_users_without_telegram(
    session_factory, monkeypatch
):
    user_id, item_id = await _create_tracking(
        session_factory,
        tg_id=None,
        target_price="100.00",
        next_price_check_at=_due_at(),
    )

    async def fake_get_prices(item_name: str, client):
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("50.00"),
                url="https://steamcommunity.com/item",
            )
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    assert bot.messages == []
    subscription = await _subscription(session_factory, user_id, item_id)
    assert subscription.last_notified_price is None
    assert len(await _history(session_factory, item_id)) == 1


async def test_worker_uses_only_user_selected_markets(
    session_factory, monkeypatch
):
    await _create_tracking(
        session_factory,
        target_price="60.00",
        markets=("csfloat",),
        next_price_check_at=_due_at(),
    )

    async def fake_get_prices(item_name: str, client):
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("1.00"),
                url="https://steamcommunity.com/item",
            ),
            MarketPrice(
                source="csfloat",
                item_name=item_name,
                price=Decimal("50.00"),
                url="https://csfloat.com/item",
            ),
            MarketPrice(
                source="lis_skins",
                item_name=item_name,
                price=Decimal("2.00"),
                url="https://lis-skins.com/item",
            ),
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    assert len(bot.messages) == 1
    assert "csfloat" in bot.messages[0].text
    assert "50.00" in bot.messages[0].text


async def test_worker_does_not_notify_without_prices_for_selected_markets(
    session_factory, monkeypatch
):
    user_id, item_id = await _create_tracking(
        session_factory,
        target_price="100.00",
        markets=("lis_skins",),
        next_price_check_at=_due_at(),
    )

    async def fake_get_prices(item_name: str, client):
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("1.00"),
                url="https://steamcommunity.com/item",
            )
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    assert bot.messages == []
    subscription = await _subscription(session_factory, user_id, item_id)
    assert subscription.last_notified_price is None
    assert len(await _history(session_factory, item_id)) == 1


async def test_worker_notifies_each_user_with_their_own_best_price(
    session_factory, monkeypatch
):
    user_a, item_id = await _create_tracking(
        session_factory,
        username="alice",
        tg_id=111,
        target_price="100.00",
        markets=("steam",),
        next_price_check_at=_due_at(),
    )
    user_b, _ = await _create_tracking(
        session_factory,
        username="bob",
        tg_id=222,
        target_price="80.00",
        markets=("csfloat",),
        item_name=ITEM_NAME,
    )

    async def fake_get_prices(item_name: str, client):
        return [
            MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal("95.00"),
                url="https://steamcommunity.com/item",
            ),
            MarketPrice(
                source="csfloat",
                item_name=item_name,
                price=Decimal("70.00"),
                url="https://csfloat.com/item",
            ),
        ]

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    bot = FakeBot()
    await price_worker.worker(bot, object())

    messages_by_chat = {message.chat_id: message for message in bot.messages}
    assert set(messages_by_chat) == {111, 222}
    assert "95.00" in messages_by_chat[111].text
    assert "steam" in messages_by_chat[111].text
    assert "70.00" in messages_by_chat[222].text
    assert "csfloat" in messages_by_chat[222].text

    subscription_a = await _subscription(session_factory, user_a, item_id)
    subscription_b = await _subscription(session_factory, user_b, item_id)
    assert Decimal(str(subscription_a.last_notified_price)) == Decimal("95.00")
    assert Decimal(str(subscription_b.last_notified_price)) == Decimal("70.00")


async def test_worker_ignores_items_that_are_not_due(
    session_factory, monkeypatch
):
    await _create_tracking(
        session_factory,
        next_price_check_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )

    calls: list[str] = []

    async def fake_get_prices(item_name: str, client):
        calls.append(item_name)
        return []

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    await price_worker.worker(FakeBot(), object())

    assert calls == []


async def test_worker_ignores_items_without_subscribers(
    session_factory, monkeypatch
):
    async with session_factory() as session:
        session.add(
            Item(
                item_name="AWP | Asiimov (Field-Tested)",
                next_price_check_at=_due_at(),
            )
        )
        await session.commit()

    calls: list[str] = []

    async def fake_get_prices(item_name: str, client):
        calls.append(item_name)
        return []

    monkeypatch.setattr(price_worker, "get_prices", fake_get_prices)
    monkeypatch.setattr(price_worker, "async_session_maker", session_factory)

    await price_worker.worker(FakeBot(), object())

    assert calls == []


async def test_worker_loop_runs_worker_then_sleeps(monkeypatch):
    calls: list[object] = []

    async def fake_worker(_bot, _client):
        calls.append("worker")
        raise RuntimeError("boom")

    async def fake_sleep(delay: int):
        calls.append(delay)
        raise asyncio.CancelledError

    monkeypatch.setattr(price_worker, "worker", fake_worker)
    monkeypatch.setattr(price_worker, "asyncio", SimpleNamespace(sleep=fake_sleep))
    monkeypatch.setattr(price_worker.logger, "exception", lambda *_args, **_kwargs: None)

    with pytest.raises(asyncio.CancelledError):
        await price_worker.worker_loop(object(), object())

    assert calls == ["worker", 30]
