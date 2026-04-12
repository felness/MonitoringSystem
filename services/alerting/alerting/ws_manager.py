"""
WebSocket connection manager — хранит активные подключения по user_id.

Позволяет AlertDetector мгновенно пушить алерты в браузер.
"""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket

from shared.logging import get_logger

logger = get_logger(__name__)


class WSManager:
    """Менеджер WebSocket-подключений с группировкой по user_id."""

    def __init__(self) -> None:
        # user_id → set of WebSocket connections
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, user_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self._connections[user_id].add(ws)
        logger.info("ws_connected", user_id=user_id, total=len(self._connections[user_id]))

    def disconnect(self, user_id: int, ws: WebSocket) -> None:
        self._connections[user_id].discard(ws)
        if not self._connections[user_id]:
            del self._connections[user_id]
        logger.info("ws_disconnected", user_id=user_id)

    async def send_alert(
        self,
        user_id: int,
        alert_type: str,
        title: str,
        message: str,
        company_name: str | None = None,
        company_id: int | None = None,
    ) -> None:
        """Отправить алерт всем активным подключениям пользователя."""
        connections = self._connections.get(user_id)
        if not connections:
            return

        payload = json.dumps({
            "type": "alert",
            "alert_type": alert_type,
            "title": title,
            "message": message,
            "company_name": company_name,
            "company_id": company_id,
        }, ensure_ascii=False)

        dead: list[WebSocket] = []
        for ws in connections:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)

        for ws in dead:
            connections.discard(ws)
        if not connections and user_id in self._connections:
            del self._connections[user_id]


# Глобальный экземпляр
ws_manager = WSManager()
