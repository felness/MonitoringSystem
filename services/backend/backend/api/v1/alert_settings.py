from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.dependencies import get_current_user, get_db
from shared.db.models import AppUser

router = APIRouter(prefix="/alert-settings", tags=["alert-settings"])


class AlertSettingsOut(BaseModel):
    score_threshold: float
    negative_spike_factor: float
    negative_spike_min: int
    is_enabled: bool


class AlertSettingsIn(BaseModel):
    score_threshold: float = Field(default=40, ge=0, le=100)
    negative_spike_factor: float = Field(default=2.0, ge=1.0, le=10.0)
    negative_spike_min: int = Field(default=3, ge=1, le=50)
    is_enabled: bool = True


@router.get("", response_model=AlertSettingsOut)
async def get_alert_settings(
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sql = text("""
        SELECT score_threshold, negative_spike_factor, negative_spike_min, is_enabled
        FROM user_alert_setting
        WHERE user_id = :user_id
    """)
    result = await db.execute(sql, {"user_id": current_user.id})
    row = result.first()
    if row:
        return dict(row._mapping)
    return AlertSettingsOut(
        score_threshold=40,
        negative_spike_factor=2.0,
        negative_spike_min=3,
        is_enabled=True,
    )


@router.put("", response_model=AlertSettingsOut)
async def update_alert_settings(
    body: AlertSettingsIn,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sql = text("""
        INSERT INTO user_alert_setting
            (user_id, score_threshold, negative_spike_factor, negative_spike_min, is_enabled, updated_at)
        VALUES
            (:user_id, :score_threshold, :negative_spike_factor, :negative_spike_min, :is_enabled, now())
        ON CONFLICT (user_id) DO UPDATE SET
            score_threshold      = EXCLUDED.score_threshold,
            negative_spike_factor = EXCLUDED.negative_spike_factor,
            negative_spike_min   = EXCLUDED.negative_spike_min,
            is_enabled           = EXCLUDED.is_enabled,
            updated_at           = now()
        RETURNING score_threshold, negative_spike_factor, negative_spike_min, is_enabled
    """)
    result = await db.execute(sql, {
        "user_id": current_user.id,
        "score_threshold": body.score_threshold,
        "negative_spike_factor": body.negative_spike_factor,
        "negative_spike_min": body.negative_spike_min,
        "is_enabled": body.is_enabled,
    })
    row = result.first()
    return dict(row._mapping)
