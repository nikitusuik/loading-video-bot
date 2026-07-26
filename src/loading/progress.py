from dataclasses import dataclass


@dataclass
class DownloadProgress:
    status: str
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed: float | None = None
    eta: int | None = None


def format_bytes(size: int | float | None) -> str:
    if size is None:
        return "неизвестно"

    size = float(size)

    if size >= 1024**3:
        return f"{size / 1024**3:.2f} ГБ"

    if size >= 1024**2:
        return f"{size / 1024**2:.1f} МБ"

    if size >= 1024:
        return f"{size / 1024:.1f} КБ"

    return f"{size:.0f} Б"


def format_speed(speed: float | None) -> str:
    if not speed:
        return "неизвестно"

    return f"{format_bytes(speed)}/с"


def format_eta(seconds: int | None) -> str:
    if seconds is None:
        return "неизвестно"

    if seconds < 60:
        return f"{seconds} сек"

    minutes, seconds = divmod(seconds, 60)

    if minutes < 60:
        return f"{minutes} мин {seconds} сек"

    hours, minutes = divmod(minutes, 60)

    return f"{hours} ч {minutes} мин"


def build_progress_bar(
    downloaded: int,
    total: int | None,
    length: int = 10,
) -> tuple[str, int | None]:
    if not total or total <= 0:
        return "░" * length, None

    ratio = min(max(downloaded / total, 0), 1)
    percent = round(ratio * 100)

    filled = round(ratio * length)
    empty = length - filled

    bar = "█" * filled + "░" * empty

    return bar, percent


def render_download_progress(
    progress: DownloadProgress,
    height: str,
) -> str:
    if progress.status == "processing":
        return (
            "⚙️ Обрабатываю видео...\n\n"
            "Объединяю видео и звук."
        )

    bar, percent = build_progress_bar(
        downloaded=progress.downloaded_bytes,
        total=progress.total_bytes,
    )

    percent_text = (
        f"{percent}%"
        if percent is not None
        else "размер уточняется"
    )

    downloaded_text = format_bytes(
        progress.downloaded_bytes
    )

    total_text = format_bytes(
        progress.total_bytes
    )

    return (
        f"⬇️ Скачиваю {height}p\n\n"
        f"{bar} {percent_text}\n\n"
        f"{downloaded_text} / {total_text}\n"
        f"Скорость: {format_speed(progress.speed)}\n"
        f"Осталось: {format_eta(progress.eta)}"
    )