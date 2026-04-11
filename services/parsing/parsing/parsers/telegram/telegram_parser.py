"""
Telegram parser via Telethon (MTProto).

source.config keys:
    channels   : list[str]  — usernames or invite links
    limit      : int        — max messages per run (default 50)
    min_id     : int        — fetch only messages with id > min_id
    media_text : bool       — include captions (default true)
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from telethon import TelegramClient
from telethon.errors import ChannelPrivateError, FloodWaitError
from telethon.tl.types import Message

from parsing.config import get_config
from parsing.parsers.base import BaseParser, ParsedItem
from shared.logging import get_logger

logger = get_logger(__name__)

_client: TelegramClient | None = None
_client_lock = asyncio.Lock()


async def get_tg_client() -> TelegramClient:
    global _client
    async with _client_lock:
        if _client is None or not _client.is_connected():
            cfg = get_config()
            _client = TelegramClient(
                cfg.telegram_session_name,
                cfg.telegram_api_id,
                cfg.telegram_api_hash,
            )
            await _client.start(phone=cfg.telegram_phone)
            logger.info("telegram_client_connected")
    return _client


async def disconnect_tg_client() -> None:
    global _client
    if _client and _client.is_connected():
        await _client.disconnect()
        logger.info("telegram_client_disconnected")


class TelegramParser(BaseParser):
    def __init__(self, source_id: int, source_config: dict[str, Any]) -> None:
        super().__init__(source_id, source_config)

    async def fetch(self) -> list[ParsedItem]:
        channels: list[str] = self.config.get("channels", [])
        if not channels:
            logger.warning("telegram_no_channels", source_id=self.source_id)
            return []

        limit: int = int(self.config.get("limit", 50))
        min_id: int = int(self.config.get("min_id", 0))
        include_media: bool = bool(self.config.get("media_text", True))

        client = await get_tg_client()
        items: list[ParsedItem] = []

        for channel in channels:
            try:
                batch = await self._fetch_channel(
                    client, channel, limit=limit, min_id=min_id, include_media=include_media
                )
                items.extend(batch)
            except ChannelPrivateError:
                logger.warning("telegram_private", channel=channel)
            except FloodWaitError as e:
                logger.warning("telegram_flood", wait_sec=e.seconds)
                await asyncio.sleep(e.seconds)
            except Exception as exc:
                logger.error("telegram_error", channel=channel, error=str(exc))

        # Сохраняем max message_id для следующего запуска
        if items:
            max_msg_id = max(
                int(item.raw_payload.get("message_id", 0))
                for item in items
                if item.raw_payload.get("message_id")
            )
            if max_msg_id > min_id:
                self.config_updates["min_id"] = max_msg_id
                logger.info(
                    "telegram_min_id_updated",
                    source_id=self.source_id,
                    old_min_id=min_id,
                    new_min_id=max_msg_id,
                )

        logger.info("telegram_done", source_id=self.source_id, count=len(items))
        return items

    async def _fetch_channel(
        self,
        client: TelegramClient,
        channel: str,
        *,
        limit: int,
        min_id: int,
        include_media: bool,
    ) -> list[ParsedItem]:
        items: list[ParsedItem] = []

        username: str | None = None
        try:
            entity = await client.get_entity(channel)
            username = getattr(entity, "username", None)
        except Exception:
            pass

        async for msg in client.iter_messages(channel, limit=limit, min_id=min_id):
            if not isinstance(msg, Message):
                continue
            text = (msg.text or "").strip()
            if not text and include_media:
                text = (msg.message or "").strip()
            if not text:
                continue

            published_at: datetime | None = None
            if msg.date:
                published_at = (
                    msg.date if msg.date.tzinfo else msg.date.replace(tzinfo=timezone.utc)
                )

            url = f"https://t.me/{username}/{msg.id}" if username else None

            items.append(ParsedItem(
                url=url,
                title=None,
                text=text,
                author=channel,
                published_at=published_at,
                external_id=str(msg.id),
                raw_payload={
                    "channel": channel,
                    "message_id": msg.id,
                    "views": getattr(msg, "views", None),
                    "forwards": getattr(msg, "forwards", None),
                },
            ))

        return items

    async def close(self) -> None:
        pass  # shared client — lifecycle managed by lifespan
