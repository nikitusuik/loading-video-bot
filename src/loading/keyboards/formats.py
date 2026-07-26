from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from loading.services.video_info import VideoFormat


def short_filesize(size: int | None) -> str:
    if size is None:
        return "?"

    gigabytes = size / 1024 / 1024 / 1024

    if gigabytes >= 1:
        rounded = round(gigabytes, 1)

        if rounded.is_integer():
            return f"{int(rounded)} гб"

        return f"{rounded} гб"

    megabytes = size / 1024 / 1024

    return f"{round(megabytes)} мб"


def build_formats_keyboard(
    formats: list[VideoFormat],
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for video_format in formats[:8]:
        builder.button(
            text=(
                f"{video_format.height}p "
                f"~{short_filesize(video_format.filesize)}"
            ),
            callback_data=(
                f"format:{video_format.format_id}:"
                f"{video_format.height}:"
                f"{1 if video_format.has_audio else 0}"
            ),
        )

    builder.adjust(2)

    builder.row(
        InlineKeyboardButton(
            text="Отмена",
            callback_data="format:cancel",
        )
    )

    return builder.as_markup()