import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN not found")


def load_allowed_users() -> set[int]:
    raw_users = os.getenv("ALLOWED_USERS", "").strip()

    if not raw_users:
        return set()

    users: set[int] = set()

    for item in raw_users.split(","):
        item = item.strip()

        if item.isdigit():
            users.add(int(item))

    return users


ALLOWED_USERS = load_allowed_users()