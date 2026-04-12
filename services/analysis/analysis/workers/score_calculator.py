"""
ScoreCalculator — воркер расчёта репутационного скора компании.

Формула (скор 0..100):
  для каждой новости за последние window_days дней:
    sentiment_value  = +1 (positive) | 0 (neutral) | -1 (negative)
    source_weight    = 1.0 (rss/html) | 0.7 (telegram) | 0.5 (other)
    confidence       = уверенность sentiment-модели 0..1
    time_decay       = exp(-days_since / window_days)
    risk_multiplier  = только для negative: legal=1.4 / financial=1.3 /
                       reputational=1.2 / operational=1.1 / none=1.0

    weight_i = source_weight × confidence × time_decay × risk_multiplier

  raw  = Σ(sentiment_value × weight_i) / Σ(weight_i)   →  −1..+1
  score = (raw + 1) / 2 × 100                           →  0..100

  Если новостей нет — score = 50.0 (нейтральный baseline).
"""
from __future__ import annotations

import asyncio
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from shared.db.models import Company, CompanyReputationScore, CompanyReputationScoreHistory
from shared.logging import get_logger

logger = get_logger(__name__)

# ── Веса источников ─────────────────────────────────────────────────────────

_SOURCE_WEIGHTS: dict[str, float] = {
    "rss":      1.0,
    "html":     1.0,
    "telegram": 0.7,
}
_SOURCE_WEIGHT_DEFAULT = 0.5

# ── Множители риска (только для negative) ────────────────────────────────────

_RISK_MULTIPLIERS: dict[str, float] = {
    "legal":         1.4,
    "financial":     1.3,
    "reputational":  1.2,
    "operational":   1.1,
    "none":          1.0,
}
_RISK_MULTIPLIER_DEFAULT = 1.0

# ── Значения тональности ─────────────────────────────────────────────────────

_SENTIMENT_VALUES: dict[str, float] = {
    "positive":  1.0,
    "neutral":   0.0,
    "negative": -1.0,
}


def _source_weight(source_type: str) -> float:
    return _SOURCE_WEIGHTS.get(source_type, _SOURCE_WEIGHT_DEFAULT)


def _risk_multiplier(label: str, risk_category: str | None) -> float:
    if label != "negative":
        return 1.0
    return _RISK_MULTIPLIERS.get(risk_category or "none", _RISK_MULTIPLIER_DEFAULT)


def _time_decay(published_at: datetime | None, now: datetime, window_days: int) -> float:
    if published_at is None:
        return 0.5
    delta_days = (now - published_at).total_seconds() / 86400
    return math.exp(-delta_days / window_days)


def _calculate_score(rows: list[dict[str, Any]], window_days: int) -> dict[str, Any]:
    """
    Вычисляет репутационный скор на основе списка записей news_sentiment.
    Каждая запись содержит: label, score, risk_category, source_type, published_at.
    """
    now = datetime.now(timezone.utc)

    weighted_sum = 0.0
    weight_total = 0.0
    positive = negative = neutral = 0

    for row in rows:
        label = row["label"]
        sentiment_val = _SENTIMENT_VALUES.get(label, 0.0)
        sw = _source_weight(row["source_type"])
        conf = float(row["confidence"])
        decay = _time_decay(row["published_at"], now, window_days)
        rm = _risk_multiplier(label, row.get("risk_category"))

        w = sw * conf * decay * rm
        weighted_sum += sentiment_val * w
        weight_total += w

        if label == "positive":
            positive += 1
        elif label == "negative":
            negative += 1
        else:
            neutral += 1

    if weight_total == 0:
        raw_score = 50.0
    else:
        raw = weighted_sum / weight_total   # -1..+1
        raw_score = round((raw + 1) / 2 * 100, 2)
        raw_score = max(0.0, min(100.0, raw_score))

    return {
        "score":          raw_score,
        "positive_count": positive,
        "negative_count": negative,
        "neutral_count":  neutral,
        "news_count":     len(rows),
    }


# ── Воркер ───────────────────────────────────────────────────────────────────

class ScoreCalculator:
    def __init__(
        self,
        session_factory: async_sessionmaker,
        poll_interval: int = 60,
        window_days: int = 30,
        history_interval_hours: int = 1,
    ) -> None:
        self._factory = session_factory
        self._poll_interval = poll_interval
        self._window_days = window_days
        self._history_interval_hours = history_interval_hours
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="score-calculator")
        logger.info("score_calculator_started", poll_interval=self._poll_interval)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("score_calculator_stopped")

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._recalculate_all()
            except Exception:
                logger.error("score_calculator_error", exc_info=True)
            await asyncio.sleep(self._poll_interval)

    async def _recalculate_all(self) -> None:
        """Пересчитывает скор для всех активных компаний у которых есть sentiment-данные."""
        since = datetime.now(timezone.utc) - timedelta(days=self._window_days)

        # Загружаем sentiment-данные за окно, обогащённые типом источника
        sql = text("""
            SELECT
                ncl.company_id,
                ns.label,
                ns.score          AS confidence,
                ns.risk_category,
                s.type            AS source_type,
                ni.published_at
            FROM news_sentiment ns
            JOIN news_company_link ncl
                ON ncl.news_item_id = ns.news_item_id
               AND ncl.company_id   = ns.company_id
            JOIN news_item ni ON ni.id = ns.news_item_id
            JOIN source    s  ON s.id  = ni.source_id
            WHERE ni.published_at >= :since
               OR ni.published_at IS NULL
        """)

        async with self._factory() as session:
            result = await session.execute(sql, {"since": since})
            all_rows = [dict(r._mapping) for r in result.all()]

        if not all_rows:
            return

        # Группируем по company_id
        by_company: dict[int, list[dict]] = {}
        for row in all_rows:
            cid = row["company_id"]
            by_company.setdefault(cid, []).append(row)

        # Вычисляем скор и пишем в БД
        records = []
        for company_id, rows in by_company.items():
            stats = _calculate_score(rows, self._window_days)
            records.append({
                "company_id":     company_id,
                "score":          stats["score"],
                "positive_count": stats["positive_count"],
                "negative_count": stats["negative_count"],
                "neutral_count":  stats["neutral_count"],
                "news_count":     stats["news_count"],
                "window_days":    self._window_days,
                "calculated_at":  datetime.now(timezone.utc),
            })

        now = datetime.now(timezone.utc)
        history_cutoff = now - timedelta(hours=self._history_interval_hours)

        async with self._factory() as session:
            # Обновляем текущий скор (upsert)
            stmt = pg_insert(CompanyReputationScore).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["company_id"],
                set_={
                    "score":          stmt.excluded.score,
                    "positive_count": stmt.excluded.positive_count,
                    "negative_count": stmt.excluded.negative_count,
                    "neutral_count":  stmt.excluded.neutral_count,
                    "news_count":     stmt.excluded.news_count,
                    "window_days":    stmt.excluded.window_days,
                    "calculated_at":  stmt.excluded.calculated_at,
                },
            )
            await session.execute(stmt)

            # Запись истории — не чаще одного раза в history_interval_hours
            last_hist_sql = text("""
                SELECT company_id, MAX(calculated_at) AS last_at
                FROM company_reputation_score_history
                WHERE company_id = ANY(:ids)
                GROUP BY company_id
            """)
            company_ids = [r["company_id"] for r in records]
            result = await session.execute(last_hist_sql, {"ids": company_ids})
            last_hist: dict[int, datetime] = {
                row.company_id: row.last_at for row in result.all()
            }

            history_records = [
                r for r in records
                if last_hist.get(r["company_id"]) is None
                or last_hist[r["company_id"]] < history_cutoff
            ]

            if history_records:
                await session.execute(
                    pg_insert(CompanyReputationScoreHistory).values(history_records)
                )

            await session.commit()

        logger.info(
            "score_calculator_done",
            companies=len(records),
            history_written=len(history_records) if history_records else 0,
            window_days=self._window_days,
        )
