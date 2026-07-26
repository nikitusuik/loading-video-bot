def format_duration(seconds: int | None) -> str:
    if not seconds:
        return "неизвестно"

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"

    return f"{minutes}:{seconds:02d}"


def format_filesize(size: int | None) -> str:
    if size is None:
        return "размер неизвестен"

    megabytes = size / 1024 / 1024

    if megabytes >= 1024:
        return f"примерно {megabytes / 1024:.2f} ГБ"

    return f"примерно {megabytes:.0f} МБ"