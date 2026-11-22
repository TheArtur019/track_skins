from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

from src.config import settings


password_hash = PasswordHash((BcryptHasher(),))


def hash_password(password: str) -> str:
    """Превращает сырой пароль в bcrypt-хэш."""
    return password_hash.hash(password)


def verify_password(clear_password: str, hashed_password: str) -> bool:
    """Сверяет введенный пароль с хэшем из БД."""
    return password_hash.verify(clear_password, hashed_password)


def create_access_token(user_id: int, expires_delta: timedelta | None = None) -> str:
    """Генерирует JWT токен для авторизации."""
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode = {
        "sub": str(user_id),  # sub (subject) - стандартное поле JWT, храним ID пользователя
        "iat": now,           # issued at - время выпуска
        "exp": expire,        # expiration - время истечения срока действия
    }

    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    return encoded_jwt


def decode_access_token(token: str) -> int | None:
    """
    Проверяет валидность токена и возвращает user_id.
    Если токен просрочен или поврежден - возвращает None.
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            return None
        return int(user_id_str)
    except (jwt.PyJWTError, ValueError):
        return None