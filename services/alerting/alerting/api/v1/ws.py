"""
WebSocket endpoint для real-time push-уведомлений.

Клиент подключается с JWT-токеном в query string:
  ws://host/api/v1/ws?token=<access_token>
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt

from alerting.core.config import get_config
from alerting.ws_manager import ws_manager

router = APIRouter()


def _get_user_id_from_token(token: str) -> int | None:
    """Декодирует JWT и возвращает user_id или None."""
    config = get_config()
    try:
        payload = jwt.decode(token, config.jwt_secret_key, algorithms=[config.jwt_algorithm])
        if payload.get("type") != "access":
            return None
        return int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        return None


@router.websocket("/api/v1/ws")
async def websocket_endpoint(ws: WebSocket, token: str = Query(...)):
    user_id = _get_user_id_from_token(token)
    if user_id is None:
        await ws.close(code=4001, reason="Invalid token")
        return

    await ws_manager.connect(user_id, ws)
    try:
        # Держим соединение открытым, слушаем ping/pong
        while True:
            # Ждём сообщение от клиента (ping) или disconnect
            data = await ws.receive_text()
            if data == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(user_id, ws)
