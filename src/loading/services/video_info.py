import asyncio
from dataclasses import dataclass
from urllib.parse import urlparse

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError


SUPPORTED_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "vk.com",
    "vkvideo.ru",
    "rutube.ru",
    "tiktok.com",
)


@dataclass
class VideoFormat:
    format_id: str
    height: int
    extension: str
    filesize: int | None
    has_audio: bool


@dataclass
class VideoInfo:
    title: str
    duration: int | None
    webpage_url: str
    thumbnail: str | None
    formats: list[VideoFormat]


def is_supported_url(url: str) -> bool:
    """
    Проверяет домен ссылки.

    Поддомены тоже поддерживаются:
    www.youtube.com, vm.tiktok.com и так далее.
    """
    try:
        hostname = urlparse(url).hostname
    except ValueError:
        return False

    if not hostname:
        return False

    hostname = hostname.lower()

    return any(
        hostname == domain
        or hostname.endswith(f".{domain}")
        for domain in SUPPORTED_DOMAINS
    )


def _extract_video_info(url: str) -> VideoInfo:
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
    }

    with YoutubeDL(options) as ydl:
        data = ydl.extract_info(
            url,
            download=False,
        )

    if not data:
        raise ValueError(
            "Сервис не вернул информацию о видео"
        )

    formats_by_height: dict[int, VideoFormat] = {}

    for item in data.get("formats", []):
        height = item.get("height")

        if not isinstance(height, int):
            continue

        # Пропускаем чистые аудиодорожки.
        if item.get("vcodec") == "none":
            continue

        # Ограничиваем разумный диапазон качества.
        if height < 240 or height > 4320:
            continue

        format_id = str(
            item.get("format_id") or ""
        )

        if not format_id:
            continue

        raw_filesize = (
            item.get("filesize")
            or item.get("filesize_approx")
        )

        filesize = (
            int(raw_filesize)
            if isinstance(raw_filesize, (int, float))
            else None
        )

        has_audio = (
            item.get("acodec")
            not in (None, "none")
        )

        current_format = VideoFormat(
            format_id=format_id,
            height=height,
            extension=str(
                item.get("ext") or ""
            ),
            filesize=filesize,
            has_audio=has_audio,
        )

        previous_format = formats_by_height.get(
            height
        )

        if previous_format is None:
            formats_by_height[height] = (
                current_format
            )
            continue

        # Для одного разрешения предпочитаем
        # готовый mp4 с аудио — без merge после скачки.
        def format_priority(
            video_format: VideoFormat,
        ) -> tuple[bool, bool, int]:
            return (
                video_format.has_audio,
                video_format.extension == "mp4",
                video_format.filesize or 0,
            )

        if (
            format_priority(current_format)
            > format_priority(previous_format)
        ):
            formats_by_height[height] = (
                current_format
            )

    formats = sorted(
        formats_by_height.values(),
        key=lambda item: item.height,
        reverse=True,
    )

    raw_duration = data.get("duration")

    duration = (
        int(raw_duration)
        if isinstance(raw_duration, (int, float))
        else None
    )

    raw_thumbnail = data.get("thumbnail")

    thumbnail = (
        str(raw_thumbnail)
        if raw_thumbnail
        else None
    )

    title = str(
        data.get("title")
        or data.get("description")
        or "Без названия"
    )

    return VideoInfo(
        title=title,
        duration=duration,
        webpage_url=str(
            data.get("webpage_url") or url
        ),
        thumbnail=thumbnail,
        formats=formats,
    )


async def extract_video_info(
    url: str,
) -> VideoInfo:
    try:
        return await asyncio.to_thread(
            _extract_video_info,
            url,
        )

    except DownloadError as error:
        raise ValueError(
            "Не удалось получить информацию о видео"
        ) from error