"""
Monitoring API — репутационный мониторинг компаний пользователя.

GET  /monitoring            — список компаний со скорами
GET  /monitoring/{id}       — детальная страница: скор + последние новости
POST /monitoring/{id}/report — GigaChat саммари за N дней
"""
from __future__ import annotations

import asyncio
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_gigachat import GigaChat
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core.dependencies import get_current_user, get_db
from backend.repositories.monitoring import MonitoringRepository
from shared.circuit_breaker import CircuitBreaker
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
_gigachat_breaker = CircuitBreaker(
    name="gigachat-report", failure_threshold=3, recovery_timeout=60.0,
)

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

    if not _gigachat_breaker.allow_request():
        retry = _gigachat_breaker.time_until_retry()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"GigaChat временно недоступен, повторите через {retry:.0f} сек.",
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
        _gigachat_breaker.record_success()
    except Exception as e:
        _gigachat_breaker.record_failure()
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


# ── PDF-экспорт ─────────────────────────────────────────────────────────────

def _generate_pdf(
    company_name: str,
    inn: str,
    score: float | None,
    positive: int,
    negative: int,
    neutral: int,
    news_count: int,
    summary: str,
    news: list[dict],
    generated_at: datetime,
) -> bytes:
    """Генерирует PDF-отчёт и возвращает байты."""
    from fpdf import FPDF
    import os

    class PDF(FPDF):
        def header(self):
            self.set_font("DejaVu", "B", 10)
            self.set_text_color(30, 64, 175)
            self.cell(0, 10, "Reputation Monitor", align="R")
            self.ln(12)

        def footer(self):
            self.set_y(-15)
            self.set_font("DejaVu", "", 8)
            self.set_text_color(148, 163, 184)
            self.cell(0, 10, f"Страница {self.page_no()}/{{nb}}", align="C")

    pdf = PDF()
    pdf.alias_nb_pages()

    # Подключаем шрифт с поддержкой кириллицы
    font_dir = os.path.join(os.path.dirname(__file__), "..", "..", "fonts")
    font_path = os.path.join(font_dir, "DejaVuSans.ttf")
    font_bold_path = os.path.join(font_dir, "DejaVuSans-Bold.ttf")

    if os.path.exists(font_path):
        pdf.add_font("DejaVu", "", font_path, uni=True)
        pdf.add_font("DejaVu", "B", font_bold_path, uni=True)
    else:
        # Fallback — скачиваем DejaVu при первом запуске
        pdf.add_font("DejaVu", "", font_path, uni=True)

    pdf.add_page()

    # Заголовок
    pdf.set_font("DejaVu", "B", 18)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 12, "Аналитический отчёт", ln=True)

    pdf.set_font("DejaVu", "", 10)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 6, f"Сгенерирован: {generated_at.strftime('%d.%m.%Y %H:%M')} UTC", ln=True)
    pdf.ln(8)

    # Информация о компании
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.rect(10, pdf.get_y(), 190, 32, style="DF")

    y_start = pdf.get_y() + 4
    pdf.set_xy(14, y_start)
    pdf.set_font("DejaVu", "B", 12)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 7, company_name, ln=True)

    pdf.set_x(14)
    pdf.set_font("DejaVu", "", 10)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 6, f"ИНН: {inn}", ln=True)

    pdf.set_x(14)
    score_text = f"{score:.1f}" if score is not None else "нет данных"
    score_label = ""
    if score is not None:
        if score >= 70:
            score_label = " (хорошая)"
        elif score >= 40:
            score_label = " (умеренная)"
        else:
            score_label = " (критическая)"
    pdf.cell(0, 6, f"Репутационный скор: {score_text}{score_label}", ln=True)

    pdf.set_y(y_start + 34)

    # Статистика тональности
    pdf.set_font("DejaVu", "B", 12)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 10, "Распределение тональности", ln=True)

    pdf.set_font("DejaVu", "", 10)
    col_w = 47.5
    pdf.set_fill_color(220, 252, 231)
    pdf.set_text_color(21, 128, 61)
    pdf.cell(col_w, 8, f"Позитивных: {positive}", border=1, fill=True, align="C")
    pdf.set_fill_color(241, 245, 249)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(col_w, 8, f"Нейтральных: {neutral}", border=1, fill=True, align="C")
    pdf.set_fill_color(254, 226, 226)
    pdf.set_text_color(185, 28, 28)
    pdf.cell(col_w, 8, f"Негативных: {negative}", border=1, fill=True, align="C")
    pdf.set_fill_color(237, 233, 254)
    pdf.set_text_color(88, 28, 135)
    pdf.cell(col_w, 8, f"Всего: {news_count}", border=1, fill=True, align="C")
    pdf.ln(12)

    # Аналитическое резюме
    pdf.set_font("DejaVu", "B", 12)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 10, "Аналитическое резюме", ln=True)

    pdf.set_font("DejaVu", "", 10)
    pdf.set_text_color(51, 65, 85)
    pdf.multi_cell(0, 6, summary)
    pdf.ln(6)

    # Таблица новостей
    if news:
        pdf.set_font("DejaVu", "B", 12)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(0, 10, f"Последние новости ({len(news)})", ln=True)

        label_map = {"positive": "Позитив", "negative": "Негатив", "neutral": "Нейтрал"}

        # Заголовок таблицы
        pdf.set_font("DejaVu", "B", 9)
        pdf.set_fill_color(241, 245, 249)
        pdf.set_text_color(51, 65, 85)
        pdf.cell(22, 7, "Дата", border=1, fill=True, align="C")
        pdf.cell(105, 7, "Заголовок", border=1, fill=True)
        pdf.cell(30, 7, "Источник", border=1, fill=True, align="C")
        pdf.cell(23, 7, "Тональн.", border=1, fill=True, align="C")
        pdf.ln()

        pdf.set_font("DejaVu", "", 8)
        for n in news[:30]:  # Макс. 30 записей в PDF
            date = ""
            if n.get("published_at"):
                date = n["published_at"].strftime("%d.%m.%Y") if hasattr(n["published_at"], "strftime") else str(n["published_at"])[:10]
            title = (n.get("title") or "")[:70]
            source = (n.get("source_name") or "")[:20]
            label = label_map.get(n.get("label", ""), n.get("label", ""))

            # Цвет строки по тональности
            if n.get("label") == "negative":
                pdf.set_fill_color(254, 242, 242)
            elif n.get("label") == "positive":
                pdf.set_fill_color(240, 253, 244)
            else:
                pdf.set_fill_color(255, 255, 255)

            pdf.set_text_color(51, 65, 85)
            pdf.cell(22, 6, date, border=1, fill=True, align="C")
            pdf.cell(105, 6, title, border=1, fill=True)
            pdf.cell(30, 6, source, border=1, fill=True, align="C")
            pdf.cell(23, 6, label, border=1, fill=True, align="C")
            pdf.ln()

    return pdf.output()


@router.post("/{company_id}/report/pdf")
async def export_report_pdf(
    company_id: int,
    body: ReportRequest,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Генерирует GigaChat-отчёт и возвращает PDF-файл."""
    repo = MonitoringRepository(db)

    company_row = await repo.get_company_for_user(current_user.id, company_id)
    if not company_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Компания не найдена")

    if not settings.gigachat_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Генерация отчётов недоступна: GIGACHAT_API_KEY не задан",
        )

    if not _gigachat_breaker.allow_request():
        retry = _gigachat_breaker.time_until_retry()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"GigaChat временно недоступен, повторите через {retry:.0f} сек.",
        )

    news = await repo.get_news_for_report(company_id, window_days=body.window_days)
    if not news:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Недостаточно данных для генерации отчёта",
        )

    # Генерируем текст через GigaChat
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
        _gigachat_breaker.record_success()
    except Exception as e:
        _gigachat_breaker.record_failure()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Ошибка генерации отчёта: {e}",
        )

    # Получаем статистику для PDF
    scores_row = await repo.get_user_companies_with_scores(current_user.id)
    company_score = None
    pos = neg = neu = total = 0
    for r in scores_row:
        if r["company_id"] == company_id:
            company_score = float(r["score"]) if r["score"] is not None else None
            pos = r["positive_count"]
            neg = r["negative_count"]
            neu = r["neutral_count"]
            total = r["news_count"]
            break

    generated_at = datetime.now(timezone.utc)

    pdf_bytes = _generate_pdf(
        company_name=company_row["name"],
        inn=company_row["inn"],
        score=company_score,
        positive=pos,
        negative=neg,
        neutral=neu,
        news_count=total,
        summary=summary,
        news=news,
        generated_at=generated_at,
    )

    from urllib.parse import quote

    date_str = generated_at.strftime('%Y%m%d')
    # ASCII fallback для старых клиентов + UTF-8 filename* для современных
    ascii_name = f"report_{company_id}_{date_str}.pdf"
    utf8_name = f"report_{company_row['name']}_{date_str}.pdf"

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{ascii_name}\"; "
                f"filename*=UTF-8''{quote(utf8_name)}"
            ),
        },
    )
