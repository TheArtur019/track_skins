from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from sqlalchemy import select
from src.database.connection import async_session_maker
from src.database.models import User, UserItem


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


@router.callback_query(F.data.startswith("stop_tracking:"))
async def stop_tracking_handler(callback: CallbackQuery) -> None:
    callback_data = callback.data or ""
    raw_item_id = callback_data.partition(":")[2]
    if not raw_item_id.isdecimal():
        await callback.answer("Не удалось определить предмет.", show_alert=True)
        return

    async with async_session_maker() as session:
        result = await session.execute(
            select(UserItem)
            .join(User, User.id == UserItem.user_id)
            .where(
                UserItem.item_id == int(raw_item_id),
                User.tg_id == callback.from_user.id,
            )
        )
        subscription = result.scalar_one_or_none()
        if subscription is not None:
            await session.delete(subscription)
            await session.commit()

    if subscription is None:
        await callback.answer("Этот предмет уже не отслеживается.")
        return

    await callback.answer("Отслеживание остановлено.")

