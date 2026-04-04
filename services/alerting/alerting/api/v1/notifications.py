"""
Notifications API

GET  /api/v1/notifications          — список уведомлений (последние 50)
GET  /api/v1/notifications/unread   — кол-во непрочитанных
POST /api/v1/notifications/read-all — отметить все прочитанными
POST /api/v1/notifications/{id}/read — отметить одно прочитанным
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from alerting.core.dependencies import get_current_user, get_db
from shared.db.models import AppUser

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    id: int
    company_id: int | None
    company_name: str | None
    alert_type: str
    title: str
    message: str
    is_read: bool
    created_at: datetime


class UnreadCount(BaseModel):
    count: int


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sql = text("""
        SELECT
            an.id,
            an.company_id,
            c.name  AS company_name,
            an.alert_type,
            an.title,
            an.message,
            an.is_read,
            an.created_at
        FROM alert_notification an
        LEFT JOIN company c ON c.id = an.company_id
        WHERE an.user_id = :user_id
        ORDER BY an.created_at DESC
        LIMIT 50
    """)
    result = await db.execute(sql, {"user_id": current_user.id})
    return [dict(r._mapping) for r in result.all()]


@router.get("/unread", response_model=UnreadCount)
async def unread_count(
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sql = text("""
        SELECT COUNT(*) AS count
        FROM alert_notification
        WHERE user_id = :user_id AND is_read = false
    """)
    result = await db.execute(sql, {"user_id": current_user.id})
    row = result.first()
    return UnreadCount(count=row.count if row else 0)


@router.post("/read-all", status_code=204)
async def mark_all_read(
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sql = text("""
        UPDATE alert_notification
        SET is_read = true
        WHERE user_id = :user_id AND is_read = false
    """)
    await db.execute(sql, {"user_id": current_user.id})


@router.post("/{notification_id}/read", status_code=204)
async def mark_read(
    notification_id: int,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sql = text("""
        UPDATE alert_notification
        SET is_read = true
        WHERE id = :id AND user_id = :user_id
    """)
    await db.execute(sql, {"id": notification_id, "user_id": current_user.id})
