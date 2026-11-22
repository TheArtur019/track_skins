from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.api.dependencies import get_current_user
from src.schemas.auth import Token, UserLogin, UserRegister, UserResponse
from src.database.connection import get_db
from src.database.models import User
from src.services.auth_service import create_access_token, hash_password, verify_password
import logging
import secrets

from src.config import settings

logger = logging.getLogger(__name__)


auth_router = APIRouter()


@auth_router.post("/register", status_code=201)
async def register(user_info: UserRegister, session: AsyncSession = Depends(get_db)):
    existing_user = await session.execute(select(User).where(User.username == user_info.username))
    if existing_user.scalar_one_or_none() is None:
        hashed_password = hash_password(user_info.password)
        user = User(username=user_info.username, hashed_password=hashed_password)
        session.add(user)
        await session.commit()
        logger.info("Зарегистрирован новый пользователь [%s]", user_info.username)
        return UserResponse.model_validate(user)
    else:
        logger.warning("Логин [%s] уже существует", user_info.username)
        raise HTTPException(409)


@auth_router.post("/login")
async def login(user_info: UserLogin, session: AsyncSession = Depends(get_db)):
    existing_user = await session.execute(select(User).where(User.username == user_info.username))
    user = existing_user.scalar_one_or_none()
    if user is None:
        logger.warning("Неверный логин [%s]", user_info.username)
        raise HTTPException(401, "Неверный логин или пароль")
    else:
        verify = verify_password(user_info.password, hashed_password=user.hashed_password)
        if verify:
            token = create_access_token(user.id)
            logger.info("Успешный вход [user_id: %s]", user.id)
            return Token(access_token=token)
        else:
            logger.warning("Неверный пароль для [%s]", user_info.username)
            raise HTTPException(401, "Неверный логин или пароль")


@auth_router.get("/me")
async def me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)


@auth_router.post("/telegram/link")
async def telegram_link(current_user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    code = secrets.token_urlsafe(32)
    current_user.tg_link_code = code
    await session.commit()
    bot_link = f"https://t.me/{settings.TG_BOT_USERNAME}?start={code}"
    return bot_link