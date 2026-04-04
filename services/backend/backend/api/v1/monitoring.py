"""
Monitoring API — репутационный мониторинг компаний пользователя.

GET  /monitoring            — список компаний со скорами
GET  /monitoring/{id}       — детальная страница: скор + последние новости
POST /monitoring/{id}/report — GigaChat саммари за N дней
"""
from __future__ import annotations

import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_gigachat import GigaChat
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core.dependencies import get_current_user, get_db
from backend.repositories.monitoring import MonitoringRepository
from backend.schemas.monitoring import (
    MonitoringCompany,
    MonitoringCompanyDetail,
    NewsItemSentiment,
    ReportRequest,
    ReportResponse,
    ScoreHistoryPoint,
    SentimentStats,
)
from shared.db.models import AppUser

router = APIRouter(prefix="/monitoring", tags=["monitoring"])

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="report")

_REPORT_SYSTEM = """Ты аналитик репутации российских компаний.
Тебе дан список последних новостей о компании с указанием тональности и категории риска.
Составь краткое аналитическое резюме (3-5 предложений) о репутационном состоянии компании.
Выдели ключевые риски, если они есть. Пиши на русском языке, деловым стилем."""

_REPORT_USER = """Компания: {company_name}
Период: последние {window_days} дней

Новости:
{news_block}

Составь краткое резюме о репутационном состоянии компании."""


def _build_news_block(news: list[dict]) -> str:
    lines = []
    for i, n in enumerate(news, 1):
        date = ""
        if n.get("published_at"):
            date = n["published_at"].strftime("%d.%m.%Y") if hasattr(n["published_at"], "strftime") else str(n["published_at"])[:10]
        label_map = {"positive": "позитивная", "negative": "негативная", "neutral": "нейтральная"}
        label = label_map.get(n.get("label", ""), n.get("label", ""))
        risk = f", риск: {n['risk_category']}" if n.get("risk_category") and n["risk_category"] != "none" else ""
        title = (n.get("title") or "")[:120] or (n.get("text") or "")[:120]
        source = n.get("source_name", "")
        lines.append(f"{i}. [{date}] {source} — {title} ({label}{risk})")
    return "\n".join(lines)


def _format_sentiment(row: dict) -> SentimentStats:
    return SentimentStats(
        score=float(row["score"]) if row["score"] is not None else None,
        positive_count=row["positive_count"],
        negative_count=row["negative_count"],
        neutral_count=row["neutral_count"],
        news_count=row["news_count"],
        calculated_at=row["calculated_at"],
    )


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("", response_model=list[MonitoringCompany])
async def list_monitoring(
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = MonitoringRepository(db)
    rows = await repo.get_user_companies_with_scores(current_user.id)
    return [
        MonitoringCompany(
            company_id=r["company_id"],
            inn=r["inn"],
            name=r["name"],
            sentiment=_format_sentiment(r),
        )
        for r in rows
    ]


@router.get("/{company_id}", response_model=MonitoringCompanyDetail)
async def get_company_monitoring(
    company_id: int,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = MonitoringRepository(db)

    company_row = await repo.get_company_for_user(current_user.id, company_id)
    if not company_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Компания не найдена")

    news_rows = await repo.get_recent_news_with_sentiment(company_id)

    recent_news = [
        NewsItemSentiment(
            news_item_id=n["news_item_id"],
            title=n["title"],
            url=n["url"],
            published_at=n["published_at"],
            source_name=n["source_name"],
            source_type=n["source_type"],
            label=n["label"],
            confidence=float(n["confidence"]),
            risk_category=n["risk_category"],
            analyzed_text=n["analyzed_text"],
        )
        for n in news_rows
    ]

    return MonitoringCompanyDetail(
        company_id=company_row["company_id"],
        inn=company_row["inn"],
        name=company_row["name"],
        sentiment=_format_sentiment(company_row),
        recent_news=recent_news,
    )


@router.get("/{company_id}/history", response_model=list[ScoreHistoryPoint])
async def get_score_history(
    company_id: int,
    days: int = 30,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = MonitoringRepository(db)
    company_row = await repo.get_company_for_user(current_user.id, company_id)
    if not company_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Компания не найдена")

    rows = await repo.get_score_history(company_id, days=days)
    return [
        ScoreHistoryPoint(
            calculated_at=r["calculated_at"],
            score=float(r["score"]),
            positive_count=r["positive_count"],
            negative_count=r["negative_count"],
            neutral_count=r["neutral_count"],
            news_count=r["news_count"],
        )
        for r in rows
    ]


@router.post("/{company_id}/report", response_model=ReportResponse)
async def generate_report(
    company_id: int,
    body: ReportRequest,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = MonitoringRepository(db)

    company_row = await repo.get_company_for_user(current_user.id, company_id)
    if not company_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Компания не найдена")

    if not settings.gigachat_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Генерация отчётов недоступна: GIGACHAT_API_KEY не задан",
        )

    news = await repo.get_news_for_report(company_id, window_days=body.window_days)
    if not news:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Недостаточно данных для генерации отчёта (нет новостей за указанный период)",
        )

    news_block = _build_news_block(news)
    prompt = _REPORT_USER.format(
        company_name=company_row["name"],
        window_days=body.window_days,
        news_block=news_block,
    )

    llm = GigaChat(
        credentials=settings.gigachat_api_key,
        scope=settings.gigachat_scope,
        model=settings.gigachat_model,
        verify_ssl_certs=False,
        profanity_check=False,
        timeout=60,
        temperature=0.3,
    )

    loop = asyncio.get_event_loop()
    try:
        response = await loop.run_in_executor(
            _executor,
            lambda: llm.invoke([
                SystemMessage(content=_REPORT_SYSTEM),
                HumanMessage(content=prompt),
            ]),
        )
        summary = response.content.strip()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Ошибка генерации отчёта: {e}",
        )

    return ReportResponse(
        company_id=company_id,
        company_name=company_row["name"],
        summary=summary,
        generated_at=datetime.now(timezone.utc),
    )
