from datetime import datetime, timedelta, timezone

import jwt
import pytest

from src.config import settings
from src.services.auth_service import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_hash_password_returns_usable_hash():
    hashed = hash_password("secret123")

    assert hashed != "secret123"
    assert verify_password("secret123", hashed) is True


def test_verify_password_rejects_wrong_password():
    hashed = hash_password("secret123")

    assert verify_password("wrong-password", hashed) is False


def test_create_access_token_contains_subject_and_expiry():
    token = create_access_token(42)
    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )

    assert payload["sub"] == "42"
    assert payload["exp"] > payload["iat"]


def test_create_access_token_respects_custom_expiry():
    before = datetime.now(timezone.utc)
    token = create_access_token(42, expires_delta=timedelta(minutes=5))
    after = datetime.now(timezone.utc)

    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)

    assert before + timedelta(minutes=4) < expires_at < after + timedelta(minutes=6)


def test_decode_access_token_returns_user_id():
    token = create_access_token(42)

    assert decode_access_token(token) == 42


def test_decode_access_token_returns_none_for_expired_token():
    token = create_access_token(42, expires_delta=timedelta(seconds=-10))

    assert decode_access_token(token) is None


def test_decode_access_token_returns_none_for_garbage():
    assert decode_access_token("not-a-jwt") is None


def test_decode_access_token_returns_none_for_wrong_secret():
    token = jwt.encode(
        {
            "sub": "42",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        "another-secret-key-with-at-least-32-bytes",
        algorithm="HS256",
    )

    assert decode_access_token(token) is None


def test_decode_access_token_returns_none_without_subject():
    token = jwt.encode(
        {"exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    assert decode_access_token(token) is None


def test_decode_access_token_returns_none_for_non_integer_subject():
    token = jwt.encode(
        {
            "sub": "not-an-int",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    assert decode_access_token(token) is None


@pytest.mark.parametrize("user_id", [1, 999, 2**31])
def test_token_roundtrip_for_different_user_ids(user_id: int):
    assert decode_access_token(create_access_token(user_id)) == user_id
