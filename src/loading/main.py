import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message

from loading.config import ALLOWED_USERS, BOT_TOKEN
from loading.formatting import format_duration
from loading.keyboards.formats import build_formats_keyboard
from loading.services.video_info import (
    extract_video_info,
    is_supported_url,
)


dispatcher = Dispatcher()

# Ключ: ID сообщения бота с кнопками.
# Значение: ID сообщения пользователя со ссылкой.
source_messages: dict[int, int] = {}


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
            "Нет доступа.\n\n"
            "Отправь /id и добавь свой Telegram ID в файл .env."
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

    url = (message.text or "").strip()

    if not url.startswith(("http://", "https://")):
        await message.answer(
            "Отправь ссылку, которая начинается с http:// или https://"
        )
        return

    if not is_supported_url(url):
        await message.answer(
            "Пока поддерживаются только YouTube, VK Видео и Rutube."
        )
        return

    status_message = await message.answer("Проверяю ссылку...")

    try:
        info = await extract_video_info(url)

    except ValueError:
        await status_message.edit_text(
            "Не удалось получить информацию о видео.\n\n"
            "Возможно, видео удалено, закрыто или требует авторизацию."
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
            "Видео найдено, но подходящие варианты качества не обнаружены."
        )
        return

    response = (
        f"🎬 <b>{info.title}</b>\n\n"
        f"Длительность: {format_duration(info.duration)}\n\n"
        f"Выбери качество:"
    )

    keyboard = build_formats_keyboard(info.formats)

    await status_message.edit_text(
        response,
        parse_mode="HTML",
        reply_markup=keyboard,
    )

    # Запоминаем, какое сообщение пользователя относится
    # к сообщению бота с кнопками.
    source_messages[status_message.message_id] = message.message_id


@dispatcher.callback_query(F.data == "format:cancel")
async def cancel_format_handler(
    callback: CallbackQuery,
) -> None:
    if callback.from_user.id not in ALLOWED_USERS:
        await callback.answer(
            "Нет доступа",
            show_alert=True,
        )
        return

    await callback.answer("Отменено")

    if callback.message is None:
        return

    bot_message_id = callback.message.message_id

    source_message_id = source_messages.pop(
        bot_message_id,
        None,
    )

    # Удаляем сообщение пользователя со ссылкой.
    if source_message_id is not None:
        try:
            await callback.bot.delete_message(
                chat_id=callback.message.chat.id,
                message_id=source_message_id,
            )
        except Exception:
            logging.exception(
                "Не удалось удалить сообщение пользователя со ссылкой"
            )

    # Удаляем сообщение бота с названием видео и кнопками.
    try:
        await callback.message.delete()
    except Exception:
        logging.exception(
            "Не удалось удалить сообщение бота"
        )


@dispatcher.callback_query(F.data.startswith("format:"))
async def format_handler(
    callback: CallbackQuery,
) -> None:
    if callback.from_user.id not in ALLOWED_USERS:
        await callback.answer(
            "Нет доступа",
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

    await callback.answer(
        f"Выбрано качество {height}p"
    )

    if callback.message:
        # Удаляем запись из временного словаря,
        # потому что выбор уже сделан.
        source_messages.pop(
            callback.message.message_id,
            None,
        )

        await callback.message.edit_text(
            f"✅ Выбрано качество: {height}p\n\n"
            f"ID формата: <code>{format_id}</code>\n\n"
            f"Следующий этап — скачивание видео.",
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