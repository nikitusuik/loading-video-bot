import asyncio
import logging
import shutil
from dataclasses import dataclass
from html import escape
from threading import Event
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
    BotCommand,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    URLInputFile,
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
    DownloadCancelled,
    download_video,
)
from loading.services.history import (
    add_history_item,
    get_user_history,
)
from loading.services.video_info import (
    extract_video_info,
    is_supported_url,
)


dispatcher = Dispatcher()

MAX_FILE_SIZE = 1900 * 1024 * 1024

# Две одновременные загрузки.
download_semaphore = asyncio.Semaphore(2)


@dataclass
class PendingVideo:
    url: str
    source_message_id: int


@dataclass
class ActiveDownload:
    user_id: int
    chat_id: int
    status_message_id: int
    cancel_event: Event


pending_videos: dict[
    tuple[int, int],
    PendingVideo,
] = {}

# Ключ — job_id конкретной загрузки.
active_downloads: dict[
    str,
    ActiveDownload,
] = {}


def is_allowed(
    message: Message,
) -> bool:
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


def build_download_cancel_keyboard(
    job_id: str,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✖️ Отменить загрузку",
                    callback_data=(
                        f"download_cancel:{job_id}"
                    ),
                )
            ]
        ]
    )


async def setup_bot_commands(
    bot: Bot,
) -> None:
    await bot.set_my_commands(
        [
            BotCommand(
                command="start",
                description="Открыть главное меню",
            ),
            BotCommand(
                command="help",
                description="Что умеет бот",
            ),
            BotCommand(
                command="history",
                description="Последние 10 загрузок",
            ),
            BotCommand(
                command="id",
                description="Показать Telegram ID",
            ),
        ]
    )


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
        pass


async def edit_status_message(
    message: Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    if message.photo:
        await message.edit_caption(
            caption=text,
            parse_mode="HTML",
            reply_markup=reply_markup,
        )
    else:
        await message.edit_text(
            text=text,
            parse_mode="HTML",
            reply_markup=reply_markup,
        )


async def progress_worker(
    message: Message,
    progress_queue: asyncio.Queue[
        DownloadProgress | None
    ],
    height: str,
    job_id: str,
) -> None:
    last_text: str | None = None

    keyboard = build_download_cancel_keyboard(
        job_id
    )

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
            await edit_status_message(
                message=message,
                text=text,
                reply_markup=keyboard,
            )
            last_text = text

        except TelegramBadRequest as error:
            if (
                "message is not modified"
                not in str(error).lower()
            ):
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


@dispatcher.message(Command("help"))
async def help_handler(
    message: Message,
) -> None:
    if not is_allowed(message):
        await message.answer("Нет доступа.")
        return

    await message.answer(
        "ℹ️ <b>Что умеет loading...</b>\n\n"
        "Отправь ссылку на видео, затем выбери "
        "нужное качество. Бот скачает файл и "
        "отправит его прямо в Telegram.\n\n"
        "<b>Поддерживаются:</b>\n"
        "• YouTube\n"
        "• VK Видео\n"
        "• Rutube\n"
        "• TikTok\n\n"
        "<b>Команды:</b>\n"
        "/start — главное меню\n"
        "/history — последние 10 загрузок\n"
        "/id — твой Telegram ID\n"
        "/help — эта справка\n\n"
        "Во время скачивания файл можно отменить "
        "кнопкой под прогрессом.\n\n"
        "Максимальный размер одного файла: "
        "примерно 1,9 ГБ.",
        parse_mode="HTML",
    )


@dispatcher.message(Command("history"))
async def history_handler(
    message: Message,
) -> None:
    if not is_allowed(message):
        await message.answer("Нет доступа.")
        return

    if message.from_user is None:
        return

    items = await get_user_history(
        message.from_user.id
    )

    if not items:
        await message.answer(
            "📚 История пока пустая."
        )
        return

    rows: list[str] = [
        "📚 <b>Последние загрузки</b>",
    ]

    for index, item in enumerate(
        items,
        start=1,
    ):
        safe_title = escape(item.title)
        safe_url = escape(
            item.url,
            quote=True,
        )

        rows.append(
            f'{index}. <a href="{safe_url}">'
            f"{safe_title}</a>"
        )

    await message.answer(
        "\n\n".join(rows),
        parse_mode="HTML",
        disable_web_page_preview=True,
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
        "Отправь ссылку на видео.\n\n"
        "<b>Поддерживаются:</b>\n"
        "• YouTube\n"
        "• VK Видео\n"
        "• Rutube\n"
        "• TikTok\n\n"
        "/help — инструкция\n"
        "/history — последние загрузки",
        parse_mode="HTML",
    )


@dispatcher.message(F.text)
async def link_handler(
    message: Message,
) -> None:
    if not is_allowed(message):
        await message.answer("Нет доступа.")
        return

    url = (message.text or "").strip()

    if not url.startswith(
        ("http://", "https://")
    ):
        await message.answer(
            "Это не похоже на ссылку.\n\n"
            "Напиши /help, чтобы посмотреть "
            "возможности и команды бота."
        )
        return

    if not is_supported_url(url):
        await message.answer(
            "Этот сайт пока не поддерживается.\n\n"
            "Поддерживаются YouTube, VK Видео, "
            "Rutube и TikTok."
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
            "Ошибка получения информации о видео"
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
        f"🎬 <b>{escape(info.title)}</b>\n\n"
        f"⏱ {format_duration(info.duration)}\n\n"
        "Выбери качество:"
    )

    keyboard = build_formats_keyboard(
        info.formats
    )

    if info.thumbnail:
        try:
            await status_message.delete()

            status_message = (
                await message.answer_photo(
                    photo=URLInputFile(
                        info.thumbnail
                    ),
                    caption=response,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            )

        except Exception:
            logging.exception(
                "Не удалось отправить обложку"
            )

            status_message = (
                await message.answer(
                    response,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            )
    else:
        await status_message.edit_text(
            response,
            parse_mode="HTML",
            reply_markup=keyboard,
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
    if callback.from_user.id not in ALLOWED_USERS:
        await callback.answer(
            "Нет доступа",
            show_alert=True,
        )
        return

    await callback.answer("Отменено")

    if callback.message is None:
        return

    key = pending_key(
        callback.message.chat.id,
        callback.message.message_id,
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
                "Не удалось удалить исходную ссылку"
            ),
        )

    try:
        await callback.message.delete()
    except Exception:
        logging.exception(
            "Не удалось удалить карточку"
        )


@dispatcher.callback_query(
    F.data.startswith("download_cancel:")
)
async def cancel_active_download_handler(
    callback: CallbackQuery,
) -> None:
    if callback.from_user.id not in ALLOWED_USERS:
        await callback.answer(
            "Нет доступа",
            show_alert=True,
        )
        return

    job_id = (
        callback.data or ""
    ).split(":", maxsplit=1)[-1]

    active_download = active_downloads.get(
        job_id
    )

    if active_download is None:
        await callback.answer(
            "Загрузка уже завершена",
            show_alert=True,
        )
        return

    if (
        active_download.user_id
        != callback.from_user.id
    ):
        await callback.answer(
            "Это не твоя загрузка",
            show_alert=True,
        )
        return

    active_download.cancel_event.set()

    await callback.answer(
        "Останавливаю загрузку…"
    )

    if callback.message is not None:
        try:
            await edit_status_message(
                callback.message,
                (
                    "🛑 <b>Останавливаю загрузку…</b>\n\n"
                    "Удаляю временные файлы."
                ),
                reply_markup=None,
            )
        except Exception:
            pass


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

    parts = (
        callback.data or ""
    ).split(":")

    if len(parts) not in {3, 4}:
        await callback.answer(
            "Некорректный формат",
            show_alert=True,
        )
        return

    _, format_id, height = parts[:3]

    has_audio = (
        parts[3] == "1"
        if len(parts) == 4
        else False
    )

    key = pending_key(
        callback.message.chat.id,
        callback.message.message_id,
    )

    pending_video = pending_videos.pop(
        key,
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

    job_id = uuid4().hex
    cancel_event = Event()

    active_downloads[job_id] = ActiveDownload(
        user_id=callback.from_user.id,
        chat_id=callback.message.chat.id,
        status_message_id=(
            callback.message.message_id
        ),
        cancel_event=cancel_event,
    )

    progress_queue: asyncio.Queue[
        DownloadProgress | None
    ] = asyncio.Queue()

    result = None
    progress_task: asyncio.Task[None] | None = None

    if download_semaphore.locked():
        await edit_status_message(
            callback.message,
            (
                "⏳ <b>Загрузка в очереди</b>\n\n"
                "Можно отменить её до начала."
            ),
            reply_markup=(
                build_download_cancel_keyboard(
                    job_id
                )
            ),
        )

    try:
        async with download_semaphore:
            if cancel_event.is_set():
                raise DownloadCancelled()

            await edit_status_message(
                callback.message,
                (
                    f"⬇️ <b>Запускаю {height}p…</b>"
                ),
                reply_markup=(
                    build_download_cancel_keyboard(
                        job_id
                    )
                ),
            )

            progress_task = asyncio.create_task(
                progress_worker(
                    message=callback.message,
                    progress_queue=progress_queue,
                    height=height,
                    job_id=job_id,
                )
            )

            result = await download_video(
                url=pending_video.url,
                format_id=format_id,
                has_audio=has_audio,
                user_id=callback.from_user.id,
                job_id=job_id,
                progress_queue=progress_queue,
                cancel_event=cancel_event,
            )

            if progress_task is not None:
                try:
                    await asyncio.wait_for(
                        progress_task,
                        timeout=5,
                    )
                except asyncio.TimeoutError:
                    progress_task.cancel()

                    try:
                        await progress_task
                    except asyncio.CancelledError:
                        pass

                progress_task = None

            if cancel_event.is_set():
                raise DownloadCancelled()

            if result.filesize > MAX_FILE_SIZE:
                await edit_status_message(
                    callback.message,
                    (
                        "❌ <b>Файл больше "
                        "1,9 ГБ</b>\n\n"
                        "Выбери качество ниже."
                    ),
                )
                return

            size_mb = (
                result.filesize
                / 1024
                / 1024
            )

            await edit_status_message(
                callback.message,
                (
                    "📤 <b>Отправляю в Telegram…</b>\n\n"
                    f"Размер: {size_mb:.1f} МБ"
                ),
                # Отмену во время отправки Telegram
                # пока не показываем.
                reply_markup=None,
            )

            await callback.message.answer_video(
                video=FSInputFile(
                    result.path
                ),
                caption=result.title,
                supports_streaming=True,
            )

            await add_history_item(
                user_id=callback.from_user.id,
                title=result.title,
                url=pending_video.url,
                height=int(height),
                filesize=result.filesize,
            )

            await delete_message_safely(
                bot=callback.bot,
                chat_id=callback.message.chat.id,
                message_id=(
                    pending_video.source_message_id
                ),
                error_text=(
                    "Не удалось удалить исходную ссылку"
                ),
            )

            try:
                await callback.message.delete()
            except Exception:
                logging.exception(
                    "Не удалось удалить статус"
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

    except DownloadCancelled:
        try:
            await edit_status_message(
                callback.message,
                (
                    "🚫 <b>Загрузка отменена</b>\n\n"
                    "Временные файлы удалены."
                ),
                reply_markup=None,
            )

            asyncio.create_task(
                delete_after(
                    message=callback.message,
                    delay=3,
                )
            )
        except Exception:
            pass

    except ValueError as error:
        try:
            await edit_status_message(
                callback.message,
                f"❌ {escape(str(error))}",
            )
        except Exception:
            pass

    except Exception:
        logging.exception(
            "Ошибка скачивания или отправки"
        )

        try:
            await edit_status_message(
                callback.message,
                (
                    "❌ <b>Не удалось скачать "
                    "или отправить видео</b>\n\n"
                    "Попробуй снова или выбери "
                    "другое качество."
                ),
            )
        except Exception:
            pass

    finally:
        active_downloads.pop(
            job_id,
            None,
        )

        if progress_task is not None:
            progress_task.cancel()

            try:
                await progress_task
            except asyncio.CancelledError:
                pass

        if result is not None:
            job_folder = result.path.parent
            user_folder = job_folder.parent

            shutil.rmtree(
                job_folder,
                ignore_errors=True,
            )

            try:
                user_folder.rmdir()
            except OSError:
                pass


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

    # Создаёт меню команд Telegram.
    # После этого при вводе /his Telegram
    # предложит команду /history.
    await setup_bot_commands(bot)

    print("loading... запущен")
    print(
        "Локальный Telegram Bot API: "
        "http://127.0.0.1:8081"
    )
    print("Одновременных загрузок: 2")
    print("Для остановки нажми Control+C")

    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()