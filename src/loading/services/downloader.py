import asyncio
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from loading.progress import DownloadProgress


DOWNLOADS_DIR = Path("downloads")

ProgressCallback = Callable[[DownloadProgress], None]


@dataclass
class DownloadResult:
    path: Path
    title: str
    filesize: int


def clear_directory(folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(
            folder,
            ignore_errors=True,
        )

    folder.mkdir(
        parents=True,
        exist_ok=True,
    )


def find_downloaded_file(folder: Path) -> Path:
    files = [
        path
        for path in folder.iterdir()
        if path.is_file()
        and path.name != ".gitkeep"
        and path.suffix not in {
            ".part",
            ".ytdl",
            ".temp",
        }
    ]

    if not files:
        raise FileNotFoundError(
            "Скачанный файл не найден"
        )

    # Сначала пытаемся найти итоговый MP4.
    mp4_files = [
        path
        for path in files
        if path.suffix.lower() == ".mp4"
    ]

    candidates = mp4_files or files

    return max(
        candidates,
        key=lambda path: path.stat().st_mtime,
    )


def download_video_sync(
    url: str,
    format_id: str,
    user_id: int,
    job_id: str,
    progress_callback: ProgressCallback,
) -> DownloadResult:
    job_folder = (
        DOWNLOADS_DIR
        / str(user_id)
        / job_id
    )

    clear_directory(job_folder)

    output_template = str(
        job_folder
        / "%(title).100B-%(id)s.%(ext)s"
    )

    # Не отправляем обновления чаще одного раза
    # примерно в две секунды.
    last_progress_update = 0.0

    def progress_hook(data: dict) -> None:
        nonlocal last_progress_update

        status = data.get("status")

        if status == "downloading":
            now = time.monotonic()

            if now - last_progress_update < 2:
                return

            last_progress_update = now

            total = (
                data.get("total_bytes")
                or data.get("total_bytes_estimate")
            )

            progress_callback(
                DownloadProgress(
                    status="downloading",
                    downloaded_bytes=int(
                        data.get("downloaded_bytes")
                        or 0
                    ),
                    total_bytes=(
                        int(total)
                        if total
                        else None
                    ),
                    speed=(
                        float(data["speed"])
                        if data.get("speed")
                        else None
                    ),
                    eta=(
                        int(data["eta"])
                        if data.get("eta") is not None
                        else None
                    ),
                )
            )

        elif status == "finished":
            progress_callback(
                DownloadProgress(
                    status="processing",
                    downloaded_bytes=int(
                        data.get("downloaded_bytes")
                        or 0
                    ),
                    total_bytes=int(
                        data.get("total_bytes")
                        or data.get(
                            "total_bytes_estimate"
                        )
                        or 0
                    )
                    or None,
                )
            )

    options = {
        "outtmpl": output_template,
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
        "progress_hooks": [
            progress_hook,
        ],
    }

    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(
                url,
                download=True,
            )

        downloaded_file = find_downloaded_file(
            job_folder
        )

        return DownloadResult(
            path=downloaded_file,
            title=str(
                info.get("title")
                or "Видео"
            ),
            filesize=(
                downloaded_file.stat().st_size
            ),
        )

    except Exception:
        shutil.rmtree(
            job_folder,
            ignore_errors=True,
        )
        raise


async def download_video(
    url: str,
    format_id: str,
    user_id: int,
    job_id: str,
    progress_queue: asyncio.Queue[
        DownloadProgress | None
    ],
) -> DownloadResult:
    loop = asyncio.get_running_loop()

    def send_progress(
        progress: DownloadProgress,
    ) -> None:
        # progress_hook работает в другом потоке.
        # Поэтому передаём данные в event loop
        # безопасным способом.
        loop.call_soon_threadsafe(
            progress_queue.put_nowait,
            progress,
        )

    try:
        return await asyncio.to_thread(
            download_video_sync,
            url,
            format_id,
            user_id,
            job_id,
            send_progress,
        )

    except DownloadError as error:
        raise ValueError(
            "Не удалось скачать выбранное качество."
        ) from error

    except FileNotFoundError as error:
        raise ValueError(
            "Видео скачалось, но итоговый файл "
            "не найден."
        ) from error

    finally:
        loop.call_soon_threadsafe(
            progress_queue.put_nowait,
            None,
        )