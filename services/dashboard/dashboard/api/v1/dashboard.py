"""
Dashboard API — агрегированная аналитика для текущего пользователя.

GET /api/v1/sources   — активные источники + кол-во новостей за 30 дней
GET /api/v1/stats     — поток новостей, распределение тональности, топ категорий риска
GET /api/v1/companies — топ-5 лучших/худших компаний по скору, падения скора за 24ч
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from dashboard.core.dependencies import get_current_user, get_db
from shared.db.models import AppUser

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


# ── Схемы ────────────────────────────────────────────────────────────────────

class SourceStat(BaseModel):
    id: int
    name: str
    type: str
    base_url: str | None
    is_active: bool
    last_fetched_at: datetime | None
    news_count_30d: int


class SentimentCount(BaseModel):
    label: str
    count: int


class RiskCount(BaseModel):
    category: str
    count: int


class NewsStats(BaseModel):
    news_today: int
    news_week: int
    news_month: int
    sentiment_distribution: list[SentimentCount]
    risk_categories: list[RiskCount]


class CompanyScore(BaseModel):
    company_id: int
    name: str
    inn: str
    score: float


class ScoreDrop(BaseModel):
    company_id: int
    name: str
    inn: str
    current_score: float
    previous_score: float
    change: float


class CompaniesOverview(BaseModel):
    top_best: list[CompanyScore]
    top_worst: list[CompanyScore]
    score_drops: list[ScoreDrop]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/sources", response_model=list[SourceStat])
async def get_sources(
    _: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    sql = text("""
        SELECT
            s.id,
            s.name,
            s.type,
            s.base_url,
            s.is_active,
            MAX(sfr.started_at)  AS last_fetched_at,
            COUNT(ni.id)         AS news_count_30d
        FROM source s
        LEFT JOIN source_fetch_run sfr ON sfr.source_id = s.id
        LEFT JOIN news_item ni
               ON ni.source_id  = s.id
              AND ni.created_at >= NOW() - INTERVAL '30 days'
        WHERE s.is_active = true
        GROUP BY s.id
        ORDER BY news_count_30d DESC
    """)
    result = await db.execute(sql)
    return [dict(r._mapping) for r in result.all()]


@router.get("/stats", response_model=NewsStats)
async def get_stats(
    _: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NewsStats:
    counts_sql = text("""
        SELECT
            COUNT(*) FILTER (WHERE created_at >= CURRENT_DATE)                    AS news_today,
            COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days')       AS news_week,
            COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '30 days')      AS news_month
        FROM news_item
        WHERE is_deleted = false
    """)
    counts_row = (await db.execute(counts_sql)).first()

    sentiment_sql = text("""
        SELECT ns.label, COUNT(*) AS count
        FROM news_sentiment ns
        JOIN news_item ni ON ni.id = ns.news_item_id
        WHERE ni.created_at >= NOW() - INTERVAL '30 days'
          AND ni.is_deleted = false
        GROUP BY ns.label
        ORDER BY count DESC
    """)
    sentiment_rows = (await db.execute(sentiment_sql)).all()

    risk_sql = text("""
        SELECT ns.risk_category AS category, COUNT(*) AS count
        FROM news_sentiment ns
        JOIN news_item ni ON ni.id = ns.news_item_id
        WHERE ni.created_at >= NOW() - INTERVAL '30 days'
          AND ni.is_deleted = false
          AND ns.risk_category IS NOT NULL
          AND ns.risk_category != 'none'
        GROUP BY ns.risk_category
        ORDER BY count DESC
    """)
    risk_rows = (await db.execute(risk_sql)).all()

    return NewsStats(
        news_today=counts_row.news_today or 0,
        news_week=counts_row.news_week or 0,
        news_month=counts_row.news_month or 0,
        sentiment_distribution=[
            SentimentCount(label=r.label, count=r.count) for r in sentiment_rows
        ],
        risk_categories=[
            RiskCount(category=r.category, count=r.count) for r in risk_rows
        ],
    )


@router.get("/companies", response_model=CompaniesOverview)
async def get_companies_overview(
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    drop_threshold: float = -3.0,
) -> CompaniesOverview:
    """
    drop_threshold — минимальное изменение скора для отображения в score_drops
    (отрицательное число, по умолчанию -3.0).
    """
    user_id = current_user.id

    best_sql = text("""
        SELECT c.id AS company_id, c.name, c.inn, crs.score
        FROM user_company uc
        JOIN company c ON c.id = uc.company_id
        JOIN company_reputation_score crs ON crs.company_id = c.id
        WHERE uc.user_id = :user_id AND c.is_active = true
        ORDER BY crs.score DESC
        LIMIT 5
    """)
    best_rows = (await db.execute(best_sql, {"user_id": user_id})).all()

    worst_sql = text("""
        SELECT c.id AS company_id, c.name, c.inn, crs.score
        FROM user_company uc
        JOIN company c ON c.id = uc.company_id
        JOIN company_reputation_score crs ON crs.company_id = c.id
        WHERE uc.user_id = :user_id AND c.is_active = true
        ORDER BY crs.score ASC
        LIMIT 5
    """)
    worst_rows = (await db.execute(worst_sql, {"user_id": user_id})).all()

    drops_sql = text("""
        SELECT
            c.id  AS company_id,
            c.name,
            c.inn,
            crs.score  AS current_score,
            hist.score AS previous_score,
            (crs.score - hist.score) AS change
        FROM user_company uc
        JOIN company c ON c.id = uc.company_id
        JOIN company_reputation_score crs ON crs.company_id = c.id
        JOIN LATERAL (
            SELECT score
            FROM company_reputation_score_history
            WHERE company_id = c.id
              AND calculated_at <= NOW() - INTERVAL '24 hours'
            ORDER BY calculated_at DESC
            LIMIT 1
        ) hist ON true
        WHERE uc.user_id = :user_id
          AND c.is_active = true
          AND (crs.score - hist.score) < :drop_threshold
        ORDER BY change ASC
        LIMIT 5
    """)
    drops_rows = (await db.execute(drops_sql, {"user_id": user_id, "drop_threshold": drop_threshold})).all()

    return CompaniesOverview(
        top_best=[
            CompanyScore(company_id=r.company_id, name=r.name, inn=r.inn, score=float(r.score))
            for r in best_rows
        ],
        top_worst=[
            CompanyScore(company_id=r.company_id, name=r.name, inn=r.inn, score=float(r.score))
            for r in worst_rows
        ],
        score_drops=[
            ScoreDrop(
                company_id=r.company_id,
                name=r.name,
                inn=r.inn,
                current_score=float(r.current_score),
                previous_score=float(r.previous_score),
                change=float(r.change),
            )
            for r in drops_rows
        ],
    )
