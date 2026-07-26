import asyncio
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


HISTORY_PATH = Path("data/history.json")
HISTORY_LIMIT = 10
history_lock = asyncio.Lock()


@dataclass
class HistoryItem:
    title: str
    url: str
    height: int
    filesize: int
    downloaded_at: str


def _read_history() -> dict[str, list[dict[str, Any]]]:
    if not HISTORY_PATH.exists():
        return {}

    try:
        with HISTORY_PATH.open(
            "r",
            encoding="utf-8",
        ) as file:
            data = json.load(file)

        if isinstance(data, dict):
            return data

    except (OSError, json.JSONDecodeError):
        pass

    return {}


def _write_history(
    history: dict[str, list[dict[str, Any]]],
) -> None:
    HISTORY_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = HISTORY_PATH.with_suffix(
        ".tmp"
    )

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            history,
            file,
            ensure_ascii=False,
            indent=2,
        )

    temporary_path.replace(HISTORY_PATH)


async def add_history_item(
    user_id: int,
    title: str,
    url: str,
    height: int,
    filesize: int,
) -> None:
    item = HistoryItem(
        title=title,
        url=url,
        height=height,
        filesize=filesize,
        downloaded_at=datetime.now().isoformat(
            timespec="seconds"
        ),
    )

    async with history_lock:
        history = await asyncio.to_thread(
            _read_history
        )

        user_key = str(user_id)
        user_history = history.get(
            user_key,
            [],
        )

        user_history.insert(
            0,
            asdict(item),
        )

        history[user_key] = user_history[
            :HISTORY_LIMIT
        ]

        await asyncio.to_thread(
            _write_history,
            history,
        )


async def get_user_history(
    user_id: int,
) -> list[HistoryItem]:
    async with history_lock:
        history = await asyncio.to_thread(
            _read_history
        )

    raw_items = history.get(
        str(user_id),
        [],
    )

    items: list[HistoryItem] = []

    for raw_item in raw_items:
        try:
            items.append(
                HistoryItem(
                    title=str(
                        raw_item["title"]
                    ),
                    url=str(
                        raw_item["url"]
                    ),
                    height=int(
                        raw_item["height"]
                    ),
                    filesize=int(
                        raw_item["filesize"]
                    ),
                    downloaded_at=str(
                        raw_item["downloaded_at"]
                    ),
                )
            )
        except (
            KeyError,
            TypeError,
            ValueError,
        ):
            continue

    return items