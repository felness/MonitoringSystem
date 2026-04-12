from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import (
    Company,
    CompanyReputationScore,
    UserCompany,
)


class MonitoringRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_user_companies_with_scores(
        self, user_id: int
    ) -> list[dict[str, Any]]:
        """
        Возвращает компании пользователя вместе с их репутационным скором.
        Компании без скора включаются с score=None.
        """
        sql = text("""
            SELECT
                c.id            AS company_id,
                c.inn,
                c.name,
                crs.score,
                COALESCE(crs.positive_count, 0) AS positive_count,
                COALESCE(crs.negative_count, 0) AS negative_count,
                COALESCE(crs.neutral_count,  0) AS neutral_count,
                COALESCE(crs.news_count,     0) AS news_count,
                crs.calculated_at
            FROM user_company uc
            JOIN company c ON c.id = uc.company_id
            LEFT JOIN company_reputation_score crs ON crs.company_id = c.id
            WHERE uc.user_id = :user_id
              AND c.is_active = true
            ORDER BY uc.created_at DESC
        """)
        result = await self._db.execute(sql, {"user_id": user_id})
        return [dict(r._mapping) for r in result.all()]

    async def get_company_for_user(
        self, user_id: int, company_id: int
    ) -> dict[str, Any] | None:
        """Проверяет доступ пользователя к компании и возвращает её данные со скором."""
        sql = text("""
            SELECT
                c.id            AS company_id,
                c.inn,
                c.name,
                crs.score,
                COALESCE(crs.positive_count, 0) AS positive_count,
                COALESCE(crs.negative_count, 0) AS negative_count,
                COALESCE(crs.neutral_count,  0) AS neutral_count,
                COALESCE(crs.news_count,     0) AS news_count,
                crs.calculated_at
            FROM user_company uc
            JOIN company c ON c.id = uc.company_id
            LEFT JOIN company_reputation_score crs ON crs.company_id = c.id
            WHERE uc.user_id   = :user_id
              AND c.id         = :company_id
              AND c.is_active  = true
        """)
        result = await self._db.execute(sql, {"user_id": user_id, "company_id": company_id})
        row = result.first()
        return dict(row._mapping) if row else None

    async def get_recent_news_with_sentiment(
        self,
        company_id: int,
        limit: int = 20,
        window_days: int = 30,
    ) -> list[dict[str, Any]]:
        """
        Последние новости компании с тональностью за window_days дней.
        """
        since = datetime.now(timezone.utc) - timedelta(days=window_days)
        sql = text("""
            SELECT
                ni.id           AS news_item_id,
                ni.title,
                ni.url,
                ni.published_at,
                s.name          AS source_name,
                s.type          AS source_type,
                ns.label,
                ns.score        AS confidence,
                ns.risk_category,
                ns.analyzed_text
            FROM news_sentiment ns
            JOIN news_company_link ncl
                ON ncl.news_item_id = ns.news_item_id
               AND ncl.company_id   = ns.company_id
            JOIN news_item ni ON ni.id = ns.news_item_id
            JOIN source    s  ON s.id  = ni.source_id
            WHERE ns.company_id = :company_id
              AND (ni.published_at >= :since OR ni.published_at IS NULL)
            ORDER BY ni.published_at DESC NULLS LAST
            LIMIT :limit
        """)
        result = await self._db.execute(sql, {
            "company_id": company_id,
            "since": since,
            "limit": limit,
        })
        return [dict(r._mapping) for r in result.all()]

    async def get_score_history(
        self,
        company_id: int,
        days: int = 30,
    ) -> list[dict[str, Any]]:
        """История репутационного скора за последние N дней."""
        since = datetime.now(timezone.utc) - timedelta(days=days)
        sql = text("""
            SELECT
                calculated_at,
                score,
                positive_count,
                negative_count,
                neutral_count,
                news_count
            FROM company_reputation_score_history
            WHERE company_id  = :company_id
              AND calculated_at >= :since
            ORDER BY calculated_at ASC
        """)
        result = await self._db.execute(sql, {"company_id": company_id, "since": since})
        return [dict(r._mapping) for r in result.all()]

    async def get_news_for_report(
        self,
        company_id: int,
        window_days: int = 7,
        limit: int = 15,
    ) -> list[dict[str, Any]]:
        """Новости для генерации саммари — текст + тональность."""
        since = datetime.now(timezone.utc) - timedelta(days=window_days)
        sql = text("""
            SELECT
                ni.title,
                ni.text,
                ni.published_at,
                s.name      AS source_name,
                ns.label,
                ns.risk_category
            FROM news_sentiment ns
            JOIN news_company_link ncl
                ON ncl.news_item_id = ns.news_item_id
               AND ncl.company_id   = ns.company_id
            JOIN news_item ni ON ni.id = ns.news_item_id
            JOIN source    s  ON s.id  = ni.source_id
            WHERE ns.company_id = :company_id
              AND (ni.published_at >= :since OR ni.published_at IS NULL)
            ORDER BY ni.published_at DESC NULLS LAST
            LIMIT :limit
        """)
        result = await self._db.execute(sql, {
            "company_id": company_id,
            "since": since,
            "limit": limit,
        })
        return [dict(r._mapping) for r in result.all()]
