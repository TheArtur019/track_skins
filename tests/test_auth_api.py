from sqlalchemy import select

from src.config import settings
from src.database.models import User
from src.services.auth_service import (
    create_access_token,
    decode_access_token,
    verify_password,
)

TEST_PASSWORD = "secret123"


async def test_register_creates_user_with_hashed_password(client, session_factory):
    response = await client.post(
        "/auth/register",
        json={"username": "new_user", "password": TEST_PASSWORD},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "new_user"
    assert body["tg_id"] is None
    assert "created_at" in body
    assert "password" not in body
    assert "hashed_password" not in body

    async with session_factory() as session:
        user = (
            await session.execute(select(User).where(User.username == "new_user"))
        ).scalar_one()

    assert user.hashed_password != TEST_PASSWORD
    assert verify_password(TEST_PASSWORD, user.hashed_password)


async def test_register_rejects_duplicate_username(client, user):
    response = await client.post(
        "/auth/register",
        json={"username": user.username, "password": TEST_PASSWORD},
    )

    assert response.status_code == 409


async def test_register_rejects_short_password(client):
    response = await client.post(
        "/auth/register",
        json={"username": "new_user", "password": "12345"},
    )

    assert response.status_code == 422


async def test_register_rejects_short_username(client):
    response = await client.post(
        "/auth/register",
        json={"username": "ab", "password": TEST_PASSWORD},
    )

    assert response.status_code == 422


async def test_login_returns_working_access_token(client, user):
    response = await client.post(
        "/auth/login",
        json={"username": user.username, "password": TEST_PASSWORD},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert decode_access_token(body["access_token"]) == user.id


async def test_login_rejects_unknown_user(client):
    response = await client.post(
        "/auth/login",
        json={"username": "unknown", "password": TEST_PASSWORD},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Неверный логин или пароль"


async def test_login_rejects_wrong_password(client, user):
    response = await client.post(
        "/auth/login",
        json={"username": user.username, "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Неверный логин или пароль"


async def test_me_returns_current_user(client, user, auth_headers):
    response = await client.get("/auth/me", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == user.id
    assert body["username"] == user.username
    assert body["tg_id"] is None


async def test_me_requires_authorization(client):
    response = await client.get("/auth/me")

    assert response.status_code == 401


async def test_me_rejects_invalid_token(client):
    response = await client.get(
        "/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Токен поврежден"


async def test_me_rejects_token_of_missing_user(client):
    response = await client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {create_access_token(999999)}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Пользователь не найден"


async def test_telegram_link_generates_code(
    client, user, auth_headers, session_factory
):
    response = await client.post("/auth/telegram/link", headers=auth_headers)

    assert response.status_code == 200
    bot_link = response.json()
    assert bot_link.startswith(
        f"https://t.me/{settings.TG_BOT_USERNAME}?start="
    )
    code = bot_link.split("start=", 1)[1]
    assert code

    async with session_factory() as session:
        updated_user = await session.get(User, user.id)
        assert updated_user is not None
        assert updated_user.tg_link_code == code


async def test_telegram_link_requires_authorization(client):
    response = await client.post("/auth/telegram/link")

    assert response.status_code == 401
