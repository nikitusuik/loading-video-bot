import asyncio
import logging
import shutil
from dataclasses import dataclass

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, Message

from loading.config import ALLOWED_USERS, BOT_TOKEN
from loading.formatting import format_duration
from loading.keyboards.formats import build_formats_keyboard
from loading.services.downloader import download_video
from loading.services.video_info import (
    extract_video_info,
    is_supported_url,
)


dispatcher = Dispatcher()

# Безопасный предел для одного итогового файла.
# Локальный Telegram Bot API поддерживает до 2000 МБ,
# но оставляем запас на погрешность и служебные данные.
MAX_FILE_SIZE = 1900 * 1024 * 1024


@dataclass
class PendingVideo:
    url: str
    source_message_id: int


# Ключ — ID сообщения бота с кнопками.
# Значение — ссылка и ID сообщения пользователя.
pending_videos: dict[int, PendingVideo] = {}


def is_allowed(message: Message) -> bool:
    if message.from_user is None:
        return False

    return message.from_user.id in ALLOWED_USERS


async def delete_message_safely(
    bot: Bot,
    chat_id: int,
    message_id: int,
    error_text: str,
) -> None:
    try:
        await bot.delete_message(
            chat_id=chat_id,
            message_id=message_id,
        )
    except Exception:
        logging.exception(error_text)


@dispatcher.message(Command("id"))
async def id_handler(
    message: Message,
) -> None:
    if message.from_user is None:
        return

    await message.answer(
        f"Твой Telegram ID:\n\n"
        f"<code>{message.from_user.id}</code>",
        parse_mode="HTML",
    )


@dispatcher.message(CommandStart())
async def start_handler(
    message: Message,
) -> None:
    if not is_allowed(message):
        await message.answer(
            "Нет доступа.\n\n"
            "Отправь /id и добавь свой Telegram ID в файл .env."
        )
        return

    await message.answer(
        "loading...\n\n"
        "Отправь ссылку на YouTube, VK Видео или Rutube."
    )


@dispatcher.message(F.text)
async def link_handler(
    message: Message,
) -> None:
    if not is_allowed(message):
        await message.answer(
            "Нет доступа."
        )
        return

    url = (message.text or "").strip()

    if not url.startswith(
        ("http://", "https://")
    ):
        await message.answer(
            "Это не похоже на ссылку.\n\n"
            "Отправь ссылку на YouTube, VK Видео или Rutube."
        )
        return

    if not is_supported_url(url):
        await message.answer(
            "Этот сайт пока не поддерживается.\n\n"
            "Поддерживаются YouTube, VK Видео и Rutube."
        )
        return

    status_message = await message.answer(
        "Проверяю ссылку..."
    )

    try:
        info = await extract_video_info(url)

    except ValueError:
        await status_message.edit_text(
            "Не удалось получить информацию о видео.\n\n"
            "Возможно, видео удалено, закрыто "
            "или требует авторизацию."
        )
        return

    except Exception:
        logging.exception(
            "Ошибка при получении информации о видео"
        )

        await status_message.edit_text(
            "Произошла неизвестная ошибка."
        )
        return

    if not info.formats:
        await status_message.edit_text(
            "Видео найдено, но подходящие варианты "
            "качества не обнаружены."
        )
        return

    response = (
        f"🎬 <b>{info.title}</b>\n\n"
        f"Длительность: "
        f"{format_duration(info.duration)}\n\n"
        f"Выбери качество:"
    )

    keyboard = build_formats_keyboard(
        info.formats
    )

    await status_message.edit_text(
        response,
        parse_mode="HTML",
        reply_markup=keyboard,
    )

    pending_videos[
        status_message.message_id
    ] = PendingVideo(
        url=url,
        source_message_id=message.message_id,
    )


@dispatcher.callback_query(
    F.data == "format:cancel"
)
async def cancel_format_handler(
    callback: CallbackQuery,
) -> None:
    if callback.from_user.id not in ALLOWED_USERS:
        await callback.answer(
            "Нет доступа",
            show_alert=True,
        )
        return

    await callback.answer(
        "Отменено"
    )

    if callback.message is None:
        return

    pending_video = pending_videos.pop(
        callback.message.message_id,
        None,
    )

    if pending_video is not None:
        await delete_message_safely(
            bot=callback.bot,
            chat_id=callback.message.chat.id,
            message_id=pending_video.source_message_id,
            error_text=(
                "Не удалось удалить сообщение "
                "пользователя со ссылкой"
            ),
        )

    try:
        await callback.message.delete()
    except Exception:
        logging.exception(
            "Не удалось удалить сообщение бота"
        )


@dispatcher.callback_query(
    F.data.startswith("format:")
)
async def format_handler(
    callback: CallbackQuery,
) -> None:
    if callback.from_user.id not in ALLOWED_USERS:
        await callback.answer(
            "Нет доступа",
            show_alert=True,
        )
        return

    if callback.message is None:
        await callback.answer(
            "Сообщение не найдено",
            show_alert=True,
        )
        return

    callback_data = callback.data or ""
    parts = callback_data.split(":")

    if len(parts) != 3:
        await callback.answer(
            "Некорректный формат",
            show_alert=True,
        )
        return

    _, format_id, height = parts

    pending_video = pending_videos.pop(
        callback.message.message_id,
        None,
    )

    if pending_video is None:
        await callback.answer(
            "Ссылка устарела. Отправь её заново.",
            show_alert=True,
        )
        return

    await callback.answer(
        f"Выбрано {height}p"
    )

    await callback.message.edit_text(
        f"⬇️ Скачиваю {height}p..."
    )

    result = None

    try:
        result = await download_video(
            url=pending_video.url,
            format_id=format_id,
            user_id=callback.from_user.id,
        )

        size_mb = (
            result.filesize
            / 1024
            / 1024
        )

        if result.filesize > MAX_FILE_SIZE:
            await callback.message.edit_text(
                "Файл получился больше 1,9 ГБ.\n\n"
                "Отправь ссылку заново "
                "и выбери качество ниже."
            )
            return

        await callback.message.edit_text(
            "📤 Отправляю видео в Telegram...\n\n"
            f"Размер: {size_mb:.1f} МБ"
        )

        video_file = FSInputFile(
            result.path
        )

        await callback.message.answer_video(
            video=video_file,
            caption=result.title,
            supports_streaming=True,
        )

        await delete_message_safely(
            bot=callback.bot,
            chat_id=callback.message.chat.id,
            message_id=pending_video.source_message_id,
            error_text=(
                "Не удалось удалить исходную ссылку"
            ),
        )

        try:
            await callback.message.delete()
        except Exception:
            logging.exception(
                "Не удалось удалить сообщение статуса"
            )

    except ValueError as error:
        await callback.message.edit_text(
            str(error)
        )

    except Exception:
        logging.exception(
            "Ошибка при скачивании "
            "или отправке видео"
        )

        await callback.message.edit_text(
            "Произошла ошибка при скачивании "
            "или отправке видео."
        )

    finally:
        # Удаляем папку пользователя после любой попытки:
        # успех, ошибка или слишком большой файл.
        if result is not None:
            shutil.rmtree(
                result.path.parent,
                ignore_errors=True,
            )


async def run_bot() -> None:
    logging.basicConfig(
        level=logging.INFO
    )

    api_server = TelegramAPIServer.from_base(
        "http://127.0.0.1:8081"
    )

    session = AiohttpSession(
        api=api_server
    )

    bot = Bot(
        token=BOT_TOKEN,
        session=session,
    )

    print("loading... запущен")
    print(
        "Локальный Telegram Bot API: "
        "http://127.0.0.1:8081"
    )
    print(
        "Для остановки нажми Control+C"
    )

    try:
        await dispatcher.start_polling(
            bot
        )
    finally:
        await bot.session.close()


def main() -> None:
    asyncio.run(
        run_bot()
    )


if __name__ == "__main__":
    main()