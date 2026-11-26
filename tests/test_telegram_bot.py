from types import SimpleNamespace

from sqlalchemy import select

import src.telegram_bot as telegram_bot
from src.database.models import User
from src.telegram_bot import start_handler


class FakeMessage:
    def __init__(self, *, from_user_id: int | None = 777) -> None:
        self.from_user = (
            SimpleNamespace(id=from_user_id) if from_user_id is not None else None
        )
        self.answers: list[str] = []

    async def answer(self, text: str) -> None:
        self.answers.append(text)


async def test_start_without_code_prompts_for_link(monkeypatch, session_factory):
    monkeypatch.setattr(telegram_bot, "async_session_maker", session_factory)
    message = FakeMessage()

    await start_handler(message, SimpleNamespace(args=None))

    assert message.answers == ["Сначала получи код привязки через сайт."]


async def test_start_with_unknown_code_returns_error(
    monkeypatch, session_factory
):
    monkeypatch.setattr(telegram_bot, "async_session_maker", session_factory)
    message = FakeMessage()

    await start_handler(message, SimpleNamespace(args="unknown-code"))

    assert message.answers == ["Получите новую ссылку на сайте"]


async def test_start_links_telegram_account(
    monkeypatch, session_factory, make_user
):
    user = await make_user("bob", tg_link_code="valid-code")
    monkeypatch.setattr(telegram_bot, "async_session_maker", session_factory)
    message = FakeMessage(from_user_id=777)

    await start_handler(message, SimpleNamespace(args="valid-code"))

    assert message.answers == ["Telegram успешно привязан"]
    async with session_factory() as session:
        updated_user = await session.get(User, user.id)
        assert updated_user is not None
        assert updated_user.tg_id == 777
        assert updated_user.tg_link_code is None


async def test_start_does_nothing_without_sender(
    monkeypatch, session_factory, make_user
):
    user = await make_user("bob", tg_link_code="valid-code")
    monkeypatch.setattr(telegram_bot, "async_session_maker", session_factory)
    message = FakeMessage(from_user_id=None)

    await start_handler(message, SimpleNamespace(args="valid-code"))

    assert message.answers == []
    async with session_factory() as session:
        result = await session.execute(select(User).where(User.id == user.id))
        unchanged_user = result.scalar_one()
        assert unchanged_user.tg_id is None
        assert unchanged_user.tg_link_code == "valid-code"
