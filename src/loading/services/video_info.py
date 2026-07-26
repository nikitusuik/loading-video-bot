import asyncio
from dataclasses import dataclass

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError


SUPPORTED_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "vk.com",
    "vkvideo.ru",
    "rutube.ru",
)


@dataclass
class VideoFormat:
    format_id: str
    height: int
    extension: str
    filesize: int | None


@dataclass
class VideoInfo:
    title: str
    duration: int | None
    webpage_url: str
    formats: list[VideoFormat]


def is_supported_url(url: str) -> bool:
    url_lower = url.lower()
    return any(domain in url_lower for domain in SUPPORTED_DOMAINS)


def _extract_video_info(url: str) -> VideoInfo:
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
    }

    with YoutubeDL(options) as ydl:
        data = ydl.extract_info(url, download=False)

    formats_by_height: dict[int, VideoFormat] = {}

    for item in data.get("formats", []):
        height = item.get("height")

        if not isinstance(height, int):
            continue

        # Оставляем только форматы с видеодорожкой.
        if item.get("vcodec") == "none":
            continue

        # Пока показываем только разумные варианты.
        if height < 360 or height > 2160:
            continue

        filesize = item.get("filesize") or item.get("filesize_approx")

        current = VideoFormat(
            format_id=str(item.get("format_id", "")),
            height=height,
            extension=str(item.get("ext", "")),
            filesize=filesize if isinstance(filesize, int) else None,
        )

        previous = formats_by_height.get(height)

        # Для каждого разрешения оставляем самый крупный вариант.
        if previous is None:
            formats_by_height[height] = current
            continue

        previous_size = previous.filesize or 0
        current_size = current.filesize or 0

        if current_size > previous_size:
            formats_by_height[height] = current

    formats = sorted(
        formats_by_height.values(),
        key=lambda video_format: video_format.height,
        reverse=True,
    )

    return VideoInfo(
        title=str(data.get("title") or "Без названия"),
        duration=data.get("duration"),
        webpage_url=str(data.get("webpage_url") or url),
        formats=formats,
    )


async def extract_video_info(url: str) -> VideoInfo:
    try:
        return await asyncio.to_thread(_extract_video_info, url)
    except DownloadError as error:
        raise ValueError("Не удалось получить информацию о видео") from error