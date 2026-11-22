from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


# 1. Данные, которые приходят при регистрации нового пользователя
class UserRegister(BaseModel):
    username: str = Field(min_length=3, max_length=64, description="Уникальный логин")
    password: str = Field(min_length=6, max_length=128, description="Сырой пароль")


# 2. Данные, которые приходят при входе (логине)
class UserLogin(BaseModel):
    username: str
    password: str


# 3. Данные, которые сервер безопасно возвращает наружу (профиль пользователя)
class UserResponse(BaseModel):
    id: int
    username: str
    tg_id: int | None = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# 4. Ответ при успешном логине (возврат токена)
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"