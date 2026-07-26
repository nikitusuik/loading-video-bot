import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

from loading.config import BOT_TOKEN


dispatcher = Dispatcher()


@dispatcher.message(CommandStart())
async def start_handler(message: Message) -> None:
    await message.answer(
        "loading...\n\n"
        "Бот работает. Скоро здесь можно будет отправлять ссылки."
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