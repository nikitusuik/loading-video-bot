import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from loading.config import ALLOWED_USERS, BOT_TOKEN


dispatcher = Dispatcher()


def is_allowed(message: Message) -> bool:
    if message.from_user is None:
        return False

    return message.from_user.id in ALLOWED_USERS


@dispatcher.message(Command("id"))
async def id_handler(message: Message) -> None:
    if message.from_user is None:
        return

    await message.answer(
        f"Твой Telegram ID:\n\n"
        f"<code>{message.from_user.id}</code>",
        parse_mode="HTML",
    )


@dispatcher.message(CommandStart())
async def start_handler(message: Message) -> None:
    if not is_allowed(message):
        await message.answer(
            "Доступ пока не настроен.\n\n"
            "Отправь команду /id и добавь свой ID в файл .env."
        )
        return

    await message.answer(
        "Отправь ссылку на видео из таких сервисов, как: YouTube, VK Видео или Rutube."
    )


async def run_bot() -> None:
    logging.basicConfig(level=logging.INFO)

    bot = Bot(token=BOT_TOKEN)

    print("loading... запущен")
    print("Для остановки нажми Control+C")

    await dispatcher.start_polling(bot)


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()