from dataclasses import dataclass


@dataclass
class DownloadProgress:
    status: str
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed: float | None = None
    eta: int | None = None


def format_bytes(
    size: int | float | None,
) -> str:
    if size is None:
        return "—"

    size = float(size)

    if size >= 1024**3:
        return f"{size / 1024**3:.2f} ГБ"

    if size >= 1024**2:
        return f"{size / 1024**2:.1f} МБ"

    if size >= 1024:
        return f"{size / 1024:.1f} КБ"

    return f"{size:.0f} Б"


def format_speed(
    speed: float | None,
) -> str:
    if not speed:
        return "—"

    return f"{format_bytes(speed)}/с"


def format_eta(
    seconds: int | None,
) -> str:
    if seconds is None:
        return "—"

    if seconds < 60:
        return f"{seconds} сек"

    minutes, remaining_seconds = divmod(
        seconds,
        60,
    )

    if minutes < 60:
        return (
            f"{minutes} мин "
            f"{remaining_seconds} сек"
        )

    hours, remaining_minutes = divmod(
        minutes,
        60,
    )

    return (
        f"{hours} ч "
        f"{remaining_minutes} мин"
    )


def build_progress_bar(
    downloaded: int,
    total: int | None,
    length: int = 14,
) -> tuple[str, int | None]:
    if not total or total <= 0:
        return "▱" * length, None

    ratio = min(
        max(downloaded / total, 0),
        1,
    )

    percent = round(ratio * 100)

    filled = round(ratio * length)
    empty = length - filled

    bar = (
        "▰" * filled
        + "▱" * empty
    )

    return bar, percent


def render_download_progress(
    progress: DownloadProgress,
    height: str,
) -> str:
    if progress.status == "processing":
        return (
            "⚙️ <b>Подготовка файла</b>\n\n"
            "<code>▰▰▰▰▰▰▰▰▰▰▰▰▰▰</code>\n\n"
            "Объединяю видео и звук…"
        )

    bar, percent = build_progress_bar(
        downloaded=progress.downloaded_bytes,
        total=progress.total_bytes,
    )

    percent_text = (
        f"{percent}%"
        if percent is not None
        else "считаю размер"
    )

    return (
        f"⬇️ <b>Скачивание · {height}p</b>\n\n"
        f"<code>{bar}</code>\n"
        f"<b>{percent_text}</b>\n\n"
        f"📦 {format_bytes(progress.downloaded_bytes)}"
        f" из {format_bytes(progress.total_bytes)}\n"
        f"⚡ {format_speed(progress.speed)}\n"
        f"⏳ {format_eta(progress.eta)}\n\n"
        "Можно отменить загрузку кнопкой ниже."
    )