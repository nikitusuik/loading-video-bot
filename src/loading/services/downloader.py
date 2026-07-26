import asyncio
import shutil
from dataclasses import dataclass
from pathlib import Path

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError


DOWNLOADS_DIR = Path("downloads")


@dataclass
class DownloadResult:
    path: Path
    title: str
    filesize: int


def clear_directory(folder: Path) -> None:
    """
    Полностью очищает папку пользователя перед новой загрузкой.
    Это удаляет остатки прошлых загрузок и недокачанные .part-файлы.
    """
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)

    folder.mkdir(parents=True, exist_ok=True)


def find_downloaded_file(folder: Path) -> Path:
    """
    Находит итоговый файл после работы yt-dlp и FFmpeg.
    """
    files = [
        path
        for path in folder.iterdir()
        if path.is_file()
        and path.name != ".gitkeep"
        and path.suffix not in {".part", ".ytdl", ".temp"}
    ]

    if not files:
        raise FileNotFoundError("Скачанный файл не найден")

    return max(
        files,
        key=lambda path: path.stat().st_mtime,
    )


def download_video_sync(
    url: str,
    format_id: str,
    user_id: int,
) -> DownloadResult:
    """
    Синхронная часть скачивания.
    Запускается в отдельном потоке через asyncio.to_thread.
    """
    user_folder = DOWNLOADS_DIR / str(user_id)

    clear_directory(user_folder)

    output_template = str(
        user_folder / "%(title).100B-%(id)s.%(ext)s"
    )

    options = {
        "outtmpl": output_template,

        # Выбранная видеодорожка + лучшая аудиодорожка.
        # Если выбранный формат уже содержит звук,
        # используется запасной вариант с одним format_id.
        "format": (
            f"{format_id}+bestaudio/"
            f"{format_id}"
        ),

        "merge_output_format": "mp4",
        "noplaylist": True,
        "restrictfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
    }

    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(
                url,
                download=True,
            )

        downloaded_file = find_downloaded_file(
            user_folder
        )

        return DownloadResult(
            path=downloaded_file,
            title=str(
                info.get("title")
                or "Видео"
            ),
            filesize=downloaded_file.stat().st_size,
        )

    except Exception:
        # Если скачивание или объединение упало,
        # сразу удаляем все временные остатки.
        shutil.rmtree(
            user_folder,
            ignore_errors=True,
        )
        raise


async def download_video(
    url: str,
    format_id: str,
    user_id: int,
) -> DownloadResult:
    """
    Асинхронная оболочка вокруг yt-dlp.
    Не блокирует обработку других событий Telegram.
    """
    try:
        return await asyncio.to_thread(
            download_video_sync,
            url,
            format_id,
            user_id,
        )

    except DownloadError as error:
        raise ValueError(
            "Не удалось скачать выбранное качество."
        ) from error

    except FileNotFoundError as error:
        raise ValueError(
            "Видео скачалось, но итоговый файл не найден."
        ) from error