from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from sqlalchemy import select
from src.database.connection import async_session_maker
from src.database.models import User


router = Router()

@router.message(Command("start"))
async def start_handler(message: Message, command: CommandObject) -> None:
    if not command.args:
        await message.answer("Сначала получи код привязки через сайт.")
        return
    async with async_session_maker() as session:
        result = await session.execute(select(User).where(User.tg_link_code == command.args))
        user = result.scalar_one_or_none()
        if not user:
            await message.answer("Получите новую ссылку на сайте")
            return
        if message.from_user is None:
            return
        user.tg_id = message.from_user.id
        user.tg_link_code = None
        await session.commit()
        await message.answer("Telegram успешно привязан")

