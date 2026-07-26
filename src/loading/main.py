import asyncio
import logging
import shutil
from dataclasses import dataclass
from uuid import uuid4

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import (
    AiohttpSession,
)
from aiogram.client.telegram import (
    TelegramAPIServer,
)
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    Message,
)

from loading.config import ALLOWED_USERS, BOT_TOKEN
from loading.formatting import format_duration
from loading.keyboards.formats import (
    build_formats_keyboard,
)
from loading.progress import (
    DownloadProgress,
    render_download_progress,
)
from loading.services.downloader import (
    download_video,
)
from loading.services.video_info import (
    extract_video_info,
    is_supported_url,
)


dispatcher = Dispatcher()

# Безопасный лимит одного итогового файла.
MAX_FILE_SIZE = 1900 * 1024 * 1024

# Одновременно могут выполняться
# максимум две загрузки.
download_semaphore = asyncio.Semaphore(2)


@dataclass
class PendingVideo:
    url: str
    source_message_id: int


# Ключ:
# (chat_id, message_id сообщения бота)
pending_videos: dict[
    tuple[int, int],
    PendingVideo,
] = {}


def is_allowed(message: Message) -> bool:
    if message.from_user is None:
        return False

    return (
        message.from_user.id
        in ALLOWED_USERS
    )


def pending_key(
    chat_id: int,
    message_id: int,
) -> tuple[int, int]:
    return chat_id, message_id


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


async def delete_after(
    message: Message,
    delay: float,
) -> None:
    await asyncio.sleep(delay)

    try:
        await message.delete()
    except Exception:
        # Сообщение мог удалить пользователь.
        pass


async def progress_worker(
    message: Message,
    progress_queue: asyncio.Queue[
        DownloadProgress | None
    ],
    height: str,
) -> None:
    last_text: str | None = None

    while True:
        progress = await progress_queue.get()

        if progress is None:
            return

        text = render_download_progress(
            progress=progress,
            height=height,
        )

        if text == last_text:
            continue

        try:
            await message.edit_text(text)
            last_text = text

        except TelegramBadRequest as error:
            # Telegram возвращает ошибку,
            # если текст сообщения не изменился.
            if "message is not modified" not in str(
                error
            ).lower():
                logging.exception(
                    "Не удалось обновить прогресс"
                )

        except Exception:
            logging.exception(
                "Ошибка обновления прогресса"
            )


@dispatcher.message(Command("id"))
async def id_handler(
    message: Message,
) -> None:
    if message.from_user is None:
        return

    await message.answer(
        "Твой Telegram ID:\n\n"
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
            "Отправь /id и добавь свой "
            "Telegram ID в файл .env."
        )
        return

    await message.answer(
        "loading...\n\n"
        "Отправь ссылку на YouTube, "
        "VK Видео или Rutube."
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
            "Поддерживаются:\n"
            "• YouTube\n"
            "• VK Видео\n"
            "• Rutube"
        )
        return

    if not is_supported_url(url):
        await message.answer(
            "Этот сайт пока не поддерживается.\n\n"
            "Поддерживаются:\n"
            "• YouTube\n"
            "• VK Видео\n"
            "• Rutube"
        )
        return

    status_message = await message.answer(
        "Проверяю ссылку..."
    )

    try:
        info = await extract_video_info(url)

    except ValueError:
        await status_message.edit_text(
            "Не удалось получить информацию "
            "о видео.\n\n"
            "Возможно, оно удалено, закрыто "
            "или требует авторизацию."
        )
        return

    except Exception:
        logging.exception(
            "Ошибка получения информации "
            "о видео"
        )

        await status_message.edit_text(
            "Произошла неизвестная ошибка."
        )
        return

    if not info.formats:
        await status_message.edit_text(
            "Видео найдено, но подходящие "
            "варианты качества не обнаружены."
        )
        return

    response = (
        f"🎬 <b>{info.title}</b>\n\n"
        f"Длительность: "
        f"{format_duration(info.duration)}\n\n"
        "Выбери качество:"
    )

    await status_message.edit_text(
        response,
        parse_mode="HTML",
        reply_markup=build_formats_keyboard(
            info.formats
        ),
    )

    key = pending_key(
        chat_id=status_message.chat.id,
        message_id=status_message.message_id,
    )

    pending_videos[key] = PendingVideo(
        url=url,
        source_message_id=message.message_id,
    )


@dispatcher.callback_query(
    F.data == "format:cancel"
)
async def cancel_format_handler(
    callback: CallbackQuery,
) -> None:
    if (
        callback.from_user.id
        not in ALLOWED_USERS
    ):
        await callback.answer(
            "Нет доступа",
            show_alert=True,
        )
        return

    await callback.answer("Отменено")

    if callback.message is None:
        return

    key = pending_key(
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
    )

    pending_video = pending_videos.pop(
        key,
        None,
    )

    if pending_video is not None:
        await delete_message_safely(
            bot=callback.bot,
            chat_id=callback.message.chat.id,
            message_id=(
                pending_video.source_message_id
            ),
            error_text=(
                "Не удалось удалить ссылку"
            ),
        )

    try:
        await callback.message.delete()
    except Exception:
        logging.exception(
            "Не удалось удалить карточку"
        )


@dispatcher.callback_query(
    F.data.startswith("format:")
)
async def format_handler(
    callback: CallbackQuery,
) -> None:
    if (
        callback.from_user.id
        not in ALLOWED_USERS
    ):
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

    parts = (
        callback.data or ""
    ).split(":")

    if len(parts) != 3:
        await callback.answer(
            "Некорректный формат",
            show_alert=True,
        )
        return

    _, format_id, height = parts

    key = pending_key(
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
    )

    pending_video = pending_videos.pop(
        key,
        None,
    )

    if pending_video is None:
        await callback.answer(
            "Ссылка устарела. "
            "Отправь её заново.",
            show_alert=True,
        )
        return

    await callback.answer(
        f"Выбрано {height}p"
    )

    # У каждой загрузки отдельная папка.
    job_id = uuid4().hex

    progress_queue: asyncio.Queue[
        DownloadProgress | None
    ] = asyncio.Queue()

    result = None
    progress_task = None

    # Если уже выполняются две задачи,
    # пользователь увидит статус ожидания.
    if download_semaphore.locked():
        await callback.message.edit_text(
            "⏳ Загрузка добавлена в очередь.\n\n"
            "Одновременно выполняются "
            "не более двух загрузок."
        )

    try:
        async with download_semaphore:
            await callback.message.edit_text(
                f"⬇️ Начинаю скачивание {height}p..."
            )

            progress_task = asyncio.create_task(
                progress_worker(
                    message=callback.message,
                    progress_queue=progress_queue,
                    height=height,
                )
            )

            result = await download_video(
                url=pending_video.url,
                format_id=format_id,
                user_id=callback.from_user.id,
                job_id=job_id,
                progress_queue=progress_queue,
            )

            if progress_task is not None:
                await progress_task
                progress_task = None

            size_mb = (
                result.filesize
                / 1024
                / 1024
            )

            if result.filesize > MAX_FILE_SIZE:
                await callback.message.edit_text(
                    "Файл получился больше "
                    "1,9 ГБ.\n\n"
                    "Отправь ссылку заново "
                    "и выбери качество ниже."
                )
                return

            await callback.message.edit_text(
                "📤 Отправляю видео "
                "в Telegram...\n\n"
                f"Размер: {size_mb:.1f} МБ"
            )

            await callback.message.answer_video(
                video=FSInputFile(result.path),
                caption=result.title,
                supports_streaming=True,
            )

            await delete_message_safely(
                bot=callback.bot,
                chat_id=callback.message.chat.id,
                message_id=(
                    pending_video.source_message_id
                ),
                error_text=(
                    "Не удалось удалить "
                    "исходную ссылку"
                ),
            )

            try:
                await callback.message.delete()
            except Exception:
                logging.exception(
                    "Не удалось удалить "
                    "сообщение статуса"
                )

            done_message = (
                await callback.bot.send_message(
                    chat_id=callback.message.chat.id,
                    text="✅ Готово",
                )
            )

            asyncio.create_task(
                delete_after(
                    message=done_message,
                    delay=3,
                )
            )

    except ValueError as error:
        await callback.message.edit_text(
            str(error)
        )

    except Exception:
        logging.exception(
            "Ошибка скачивания или отправки"
        )

        try:
            await callback.message.edit_text(
                "Произошла ошибка при "
                "скачивании или отправке видео."
            )
        except Exception:
            pass

    finally:
        if progress_task is not None:
            progress_task.cancel()

            try:
                await progress_task
            except asyncio.CancelledError:
                pass

        if result is not None:
            # Удаляем папку конкретной задачи.
            shutil.rmtree(
                result.path.parent,
                ignore_errors=True,
            )

            # Если папка пользователя стала
            # пустой — тоже удаляем её.
            user_folder = result.path.parent.parent

            try:
                user_folder.rmdir()
            except OSError:
                pass


async def run_bot() -> None:
    logging.basicConfig(
        level=logging.INFO
    )

    api_server = (
        TelegramAPIServer.from_base(
            "http://127.0.0.1:8081"
        )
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
        "Одновременных загрузок: 2"
    )
    print(
        "Для остановки нажми Control+C"
    )

    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()