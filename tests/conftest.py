"""Общие фикстуры тестов.

Переменные окружения выставляются до импорта модулей ``src``: ``src.config``
и ``src.database.connection`` читают их на этапе импорта.
"""

from __future__ import annotations

import os
import tempfile
from datetime import datetime
from decimal import Decimal
from typing import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import BigInteger, event, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

_TEST_DIR = tempfile.mkdtemp(prefix="track_skins_tests_")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TEST_DIR}/app.db"
os.environ["SECRET_KEY"] = "test-secret-key-with-at-least-32-bytes!"
os.environ["ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "60"
os.environ["TG_BOT_TOKEN"] = "123456:TEST_TOKEN"
os.environ["TG_BOT_USERNAME"] = "track_skins_test_bot"

from src.api.dependencies import get_http_client  # noqa: E402
from src.database.connection import get_db  # noqa: E402
from src.database.models import (  # noqa: E402
    Base,
    Item,
    User,
    UserItem,
    UserItemMarket,
)
from src.services.auth_service import create_access_token, hash_password  # noqa: E402

TEST_PASSWORD = "secret123"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)
DEFAULT_ITEM_NAME = "AK-47 | Redline (Field-Tested)"


# SQLite не поддерживает AUTOINCREMENT для BIGINT (PriceHistory.id),
# поэтому в тестовой БД рендерим BigInteger как INTEGER.
@compiles(BigInteger, "sqlite")
def _compile_big_integer_sqlite(_type, _compiler, **_kwargs) -> str:
    return "INTEGER"


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    """Отдельная in-memory SQLite БД на каждый тест."""
    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine.sync_engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    try:
        yield test_engine
    finally:
        await test_engine.dispose()


@pytest_asyncio.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


@pytest.fixture
def make_user(session_factory: async_sessionmaker[AsyncSession]):
    async def _make_user(
        username: str = "alice",
        *,
        tg_id: int | None = None,
        tg_link_code: str | None = None,
    ) -> User:
        async with session_factory() as session:
            user = User(
                username=username,
                hashed_password=TEST_PASSWORD_HASH,
                tg_id=tg_id,
                tg_link_code=tg_link_code,
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
            return user

    return _make_user


@pytest_asyncio.fixture
async def user(make_user) -> User:
    return await make_user()


@pytest.fixture
def make_tracked_item(session_factory: async_sessionmaker[AsyncSession]):
    async def _make_tracked_item(
        user: User,
        *,
        item_name: str = DEFAULT_ITEM_NAME,
        target_price: str | Decimal = "10.00",
        markets: tuple[str, ...] = ("steam",),
        next_price_check_at: datetime | None = None,
        last_notified_price: str | Decimal | None = None,
    ) -> Item:
        async with session_factory() as session:
            existing = await session.execute(
                select(Item).where(Item.item_name == item_name)
            )
            item = existing.scalar_one_or_none()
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
                    target_price=Decimal(str(target_price)),
                    last_notified_price=(
                        Decimal(str(last_notified_price))
                        if last_notified_price is not None
                        else None
                    ),
                )
            )
            session.add_all(
                UserItemMarket(
                    user_id=user.id,
                    item_id=item.id,
                    source=source,
                )
                for source in markets
            )
            await session.commit()
            await session.refresh(item)
            return item

    return _make_tracked_item


@pytest_asyncio.fixture
async def auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


@pytest_asyncio.fixture
async def app_http_client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


@pytest_asyncio.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
    app_http_client: httpx.AsyncClient,
) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP-клиент к FastAPI-приложению без запуска lifespan."""
    from src.main import app

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    async def _override_get_http_client() -> httpx.AsyncClient:
        return app_http_client

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_http_client] = _override_get_http_client

    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
