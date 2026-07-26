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
    if folder.exists():
        shutil.rmtree(folder)

    folder.mkdir(parents=True, exist_ok=True)


def find_downloaded_file(folder: Path) -> Path:
    files = [
        path
        for path in folder.iterdir()
        if path.is_file()
        and path.name != ".gitkeep"
        and path.suffix not in {".part", ".ytdl"}
    ]

    if not files:
        raise FileNotFoundError("Скачанный файл не найден")

    return max(files, key=lambda path: path.stat().st_mtime)


def download_video_sync(
    url: str,
    format_id: str,
    user_id: int,
) -> DownloadResult:
    user_folder = DOWNLOADS_DIR / str(user_id)

    clear_directory(user_folder)

    output_template = str(
        user_folder / "%(title).100B-%(id)s.%(ext)s"
    )

    options = {
        "outtmpl": output_template,
        "format": f"{format_id}+bestaudio/{format_id}",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "restrictfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "socket_timeout": 30,
    }

    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(
            url,
            download=True,
        )

    downloaded_file = find_downloaded_file(user_folder)

    return DownloadResult(
        path=downloaded_file,
        title=str(info.get("title") or "Видео"),
        filesize=downloaded_file.stat().st_size,
    )


async def download_video(
    url: str,
    format_id: str,
    user_id: int,
) -> DownloadResult:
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