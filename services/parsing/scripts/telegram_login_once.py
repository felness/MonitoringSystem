"""
Одноразовый вход Telethon: создаёт telegram_session/rm_parsing.session.

Запуск с хоста (интерактивно — код из Telegram/SMS):
  cd services/parsing && poetry run python scripts/telegram_login_once.py

"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, _, val = s.partition("=")
        key, val = key.strip(), val.strip().strip("'").strip('"')
        if key:
            os.environ.setdefault(key, val)


async def _main() -> None:
    from telethon import TelegramClient

    root = Path(__file__).resolve().parent.parent
    _load_env_file(root / ".env")

    session_dir = root / "telegram_session"
    session_dir.mkdir(parents=True, exist_ok=True)
    session_path = session_dir / "rm_parsing"

    api_id = int(os.environ["TELEGRAM_API_ID"])
    api_hash = os.environ["TELEGRAM_API_HASH"]
    phone = os.environ.get("TELEGRAM_PHONE")

    client = TelegramClient(str(session_path), api_id, api_hash)
    await client.start(phone=phone)
    print("Session file:", session_path.with_suffix(".session"))
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(_main())
