import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from loading.config import ALLOWED_USERS, BOT_TOKEN
from loading.formatting import format_duration, format_filesize
from loading.services.video_info import (
    extract_video_info,
    is_supported_url,
)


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
            "Ты не избранный соре.\n\n"
        )
        return

    await message.answer(
        "loading...\n\n"
        "Отправь ссылку на YouTube, VK Видео или Rutube."
    )


@dispatcher.message(F.text)
async def link_handler(message: Message) -> None:
    if not is_allowed(message):
        await message.answer("Нет доступа.")
        return

    text = (message.text or "").strip()

    if not text.startswith(("http://", "https://")):
        await message.answer(
            "Отправь ссылку, которая начинается с http:// или https://"
        )
        return

    if not is_supported_url(text):
        await message.answer(
            "Пока поддерживаются только YouTube, VK Видео и Rutube."
        )
        return

    status_message = await message.answer(
        "Проверяю ссылку..."
    )

    try:
        info = await extract_video_info(text)
    except ValueError:
        await status_message.edit_text(
            "Не удалось прочитать видео.\n\n"
            "Возможно, оно закрыто, удалено или требует авторизацию."
        )
        return
    except Exception:
        logging.exception("Ошибка при получении информации о видео")

        await status_message.edit_text(
            "Произошла неизвестная ошибка."
        )
        return

    if not info.formats:
        await status_message.edit_text(
            "Видео найдено, но подходящие качества не обнаружены."
        )
        return

    formats_text = "\n".join(
        (
            f"• {video_format.height}p — "
            f"{format_filesize(video_format.filesize)}"
        )
        for video_format in info.formats[:8]
    )

    response = (
        f"🎬 <b>{info.title}</b>\n\n"
        f"⏱ Длительность: {format_duration(info.duration)}\n\n"
        f"<b>Доступные качества:</b>\n"
        f"{formats_text}\n\n"
        f"На следующем этапе добавим кнопки выбора."
    )

    await status_message.edit_text(
        response,
        parse_mode="HTML",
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