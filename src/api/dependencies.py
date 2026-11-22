from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from src.database.models import User
from src.services.auth_service import decode_access_token
from src.database.connection import get_db
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
import httpx

security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), session: AsyncSession = Depends(get_db)):
    token = credentials.credentials
    user_id = decode_access_token(token)
    if not user_id:
        raise HTTPException(401, detail="Токен поврежден")
    query = await session.execute(select(User).where(User.id == user_id))
    user = query.scalar_one_or_none()
    if not user:
        raise HTTPException(401, detail="Пользователь не найден")
    return user

async def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client