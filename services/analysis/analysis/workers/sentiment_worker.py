"""
SentimentWorker — гибридный воркер для определения тональности новостей
по отношению к конкретным компаниям (aspect-based sentiment analysis).

Pipeline:
  Stage 1 — ONNX model (seara/rubert-tiny2-russian-sentiment)
    • Из текста извлекаются предложения, упоминающие компанию
    • Модель даёт label (negative/neutral/positive) + confidence score

  Stage 2 — GigaChat (только для неоднозначных случаев)
    • Условие: label == 'neutral' AND score < gigachat_threshold
    • Отправляется батч неопределённых пар (компания, текст) → модель уточняет

  Risk category — GigaChat (только для negative)
    • Батч-запрос: [(компания, текст), ...]
    • Категории: financial / legal / reputational / operational / none
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from langchain_gigachat import GigaChat
from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from analysis.sentiment.client import SentimentClient, SentimentResult
from shared.circuit_breaker import CircuitBreaker
from shared.db.models import Company, CompanyAlias, NewsSentiment
from shared.logging import get_logger

logger = get_logger(__name__)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sentiment")

_METHOD_MODEL = "model"
_METHOD_GIGACHAT = "gigachat"

_RISK_CATEGORIES = {"financial", "legal", "reputational", "operational", "none"}

# ── Утилиты ─────────────────────────────────────────────────────────────────

def _split_sentences(text: str) -> list[str]:
    """Разбивает текст на предложения."""
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _extract_relevant_text(
    text: str,
    company_names: set[str],
    window: int = 2,
    max_chars: int = 512,
) -> str:
    """
    Извлекает предложения, упоминающие компанию, с контекстным окном.
    Если совпадений нет — возвращает первые max_chars символов.
    """
    sentences = _split_sentences(text)
    names_lower = {n.lower() for n in company_names if n}
    relevant: set[int] = set()

    for i, sent in enumerate(sentences):
        sent_lower = sent.lower()
        if any(name in sent_lower for name in names_lower):
            for j in range(max(0, i - window), min(len(sentences), i + window + 1)):
                relevant.add(j)

    if not relevant:
        return text[:max_chars]

    result = " ".join(sentences[i] for i in sorted(relevant))
    return result[:max_chars]


# ── GigaChat промпты ─────────────────────────────────────────────────────────

_SENTIMENT_SYSTEM = """Ты аналитик тональности новостей.
Для каждой пары (компания, текст) определи тональность текста по отношению к этой компании.
Ответь ТОЛЬКО валидным JSON без пояснений."""

_SENTIMENT_USER = """Определи тональность для каждой пары. Допустимые значения: positive, negative, neutral.

{items}

Ответь строго в формате JSON: {{"1": "negative", "2": "neutral", ...}}"""

_RISK_SYSTEM = """Ты аналитик репутационных рисков.
Для каждой пары (компания, текст) определи категорию риска.
Категории: financial (финансовые), legal (юридические/регуляторные), reputational (репутационные), operational (операционные), none (нет значимого риска).
Ответь ТОЛЬКО валидным JSON без пояснений."""

_RISK_USER = """Определи категорию риска для каждой пары.

{items}

Ответь строго в формате JSON: {{"1": "financial", "2": "legal", ...}}"""


@dataclass
class _PendingItem:
    news_item_id: int
    company_id: int
    company_names: set[str]
    analyzed_text: str
    label: str
    score: float
    method: str
    risk_category: str | None = None


# ── Основной воркер ─────────────────────────────────────────────────────────

class SentimentWorker:
    def __init__(
        self,
        session_factory: async_sessionmaker,
        sentiment_client: SentimentClient,
        gigachat_api_key: str = "",
        gigachat_model: str = "GigaChat-2-Max",
        gigachat_concurrency: int = 2,
        gigachat_chunk_size: int = 20,
        poll_interval: int = 30,
        batch_size: int = 50,
        gigachat_threshold: float = 0.60,
    ) -> None:
        self._factory = session_factory
        self._client = sentiment_client
        self._api_key = gigachat_api_key
        self._model = gigachat_model
        self._gigachat_chunk_size = gigachat_chunk_size
        self._poll_interval = poll_interval
        self._batch_size = batch_size
        self._gigachat_threshold = gigachat_threshold
        self._semaphore = asyncio.Semaphore(gigachat_concurrency)
        self._breaker = CircuitBreaker(
            name="gigachat-sentiment", failure_threshold=3, recovery_timeout=60.0,
        )
        self._llm: GigaChat | None = None
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        if self._api_key:
            self._llm = GigaChat(
                credentials=self._api_key,
                scope="GIGACHAT_API_CORP",
                model=self._model,
                verify_ssl_certs=False,
                profanity_check=False,
                timeout=60,
                temperature=0.0,
            )
            logger.info("sentiment_gigachat_initialized", model=self._model)
        else:
            logger.warning("sentiment_gigachat_disabled", reason="GIGACHAT_API_KEY not set")

        self._running = True
        self._task = asyncio.create_task(self._loop(), name="sentiment-worker")
        logger.info("sentiment_worker_started", poll_interval=self._poll_interval)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("sentiment_worker_stopped")

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._process_batch()
            except Exception:
                logger.error("sentiment_loop_error", exc_info=True)
            await asyncio.sleep(self._poll_interval)

    # ── Батч ────────────────────────────────────────────────────────────────

    async def _process_batch(self) -> None:
        # Загружаем необработанные пары (news_item, company) без sentiment
        rows = await self._fetch_unprocessed()
        if not rows:
            return

        logger.info("sentiment_batch_start", count=len(rows))

        # Загружаем алиасы компаний для извлечения предложений
        company_ids = list({r["company_id"] for r in rows})
        aliases_map = await self._load_aliases(company_ids)

        # ── Stage 1: ONNX model ──────────────────────────────────────────
        texts_for_model: list[str] = []
        pending: list[_PendingItem] = []

        for row in rows:
            names = aliases_map.get(row["company_id"], {row["company_name"]})
            analyzed = _extract_relevant_text(row["news_text"], names)
            texts_for_model.append(analyzed)
            pending.append(_PendingItem(
                news_item_id=row["news_item_id"],
                company_id=row["company_id"],
                company_names=names,
                analyzed_text=analyzed,
                label="neutral",
                score=0.0,
                method=_METHOD_MODEL,
            ))

        model_results: list[SentimentResult] = await self._client.predict_batch(texts_for_model)

        ambiguous: list[tuple[int, _PendingItem]] = []  # (index, item)

        for i, (item, result) in enumerate(zip(pending, model_results)):
            item.label = result.label
            item.score = result.score
            item.method = _METHOD_MODEL

            # Если неоднозначно — отправим в GigaChat
            if result.label == "neutral" and result.score < self._gigachat_threshold:
                ambiguous.append((i, item))

        # ── Stage 2: GigaChat для неоднозначных ─────────────────────────
        if ambiguous and self._llm is not None:
            await self._resolve_ambiguous(ambiguous)

        # ── Risk category для негативных ────────────────────────────────
        negative = [(i, item) for i, item in enumerate(pending) if item.label == "negative"]
        if negative and self._llm is not None:
            await self._assign_risk_categories(negative)

        # ── Сохранение ───────────────────────────────────────────────────
        records = [
            {
                "news_item_id":  item.news_item_id,
                "company_id":    item.company_id,
                "label":         item.label,
                "score":         round(item.score, 4),
                "method":        item.method,
                "risk_category": item.risk_category,
                "analyzed_text": item.analyzed_text,
            }
            for item in pending
        ]
        saved = await self._bulk_upsert(records)
        logger.info("sentiment_batch_done", processed=len(pending), saved=saved)

    # ── GigaChat вызовы ──────────────────────────────────────────────────────

    async def _resolve_ambiguous(self, ambiguous: list[tuple[int, _PendingItem]]) -> None:
        """Уточняет тональность для неоднозначных случаев через GigaChat."""
        if not self._breaker.allow_request():
            logger.warning("sentiment_gigachat_circuit_open", phase="resolve_ambiguous")
            return

        chunks = [
            ambiguous[i: i + self._gigachat_chunk_size]
            for i in range(0, len(ambiguous), self._gigachat_chunk_size)
        ]
        for chunk in chunks:
            if not self._breaker.allow_request():
                break
            items_text = "\n".join(
                f"{n + 1}. Компания: {list(item.company_names)[0]}. Текст: {item.analyzed_text[:300]}"
                for n, (_, item) in enumerate(chunk)
            )
            prompt = _SENTIMENT_USER.format(items=items_text)
            try:
                async with self._semaphore:
                    response = await asyncio.get_event_loop().run_in_executor(
                        _executor,
                        lambda p=prompt: self._llm.invoke([
                            SystemMessage(content=_SENTIMENT_SYSTEM),
                            HumanMessage(content=p),
                        ]),
                    )
                raw = response.content.strip()
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL)
                mapping: dict[str, str] = json.loads(raw)
                self._breaker.record_success()
                for n, (_, item) in enumerate(chunk):
                    val = mapping.get(str(n + 1), "").lower()
                    if val in ("positive", "negative", "neutral"):
                        item.label = val
                        item.score = 0.75
                        item.method = _METHOD_GIGACHAT
            except Exception as e:
                self._breaker.record_failure()
                logger.warning("sentiment_gigachat_resolve_failed", error=str(e))

    async def _assign_risk_categories(self, negative: list[tuple[int, _PendingItem]]) -> None:
        """Определяет категорию риска для негативных новостей через GigaChat."""
        if not self._breaker.allow_request():
            logger.warning("sentiment_gigachat_circuit_open", phase="risk_categories")
            return

        chunks = [
            negative[i: i + self._gigachat_chunk_size]
            for i in range(0, len(negative), self._gigachat_chunk_size)
        ]
        for chunk in chunks:
            if not self._breaker.allow_request():
                break
            items_text = "\n".join(
                f"{n + 1}. Компания: {list(item.company_names)[0]}. Текст: {item.analyzed_text[:300]}"
                for n, (_, item) in enumerate(chunk)
            )
            prompt = _RISK_USER.format(items=items_text)
            try:
                async with self._semaphore:
                    response = await asyncio.get_event_loop().run_in_executor(
                        _executor,
                        lambda p=prompt: self._llm.invoke([
                            SystemMessage(content=_RISK_SYSTEM),
                            HumanMessage(content=p),
                        ]),
                    )
                raw = response.content.strip()
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL)
                mapping: dict[str, str] = json.loads(raw)
                self._breaker.record_success()
                for n, (_, item) in enumerate(chunk):
                    val = mapping.get(str(n + 1), "none").lower()
                    item.risk_category = val if val in _RISK_CATEGORIES else "none"
            except Exception as e:
                self._breaker.record_failure()
                logger.warning("sentiment_gigachat_risk_failed", error=str(e))

    # ── БД ───────────────────────────────────────────────────────────────────

    async def _fetch_unprocessed(self) -> list[dict[str, Any]]:
        """
        Возвращает news_company_link записи без sentiment,
        обогащённые текстом новости и именем компании.
        """
        sql = text("""
            SELECT
                ncl.news_item_id,
                ncl.company_id,
                ni.text   AS news_text,
                c.name    AS company_name
            FROM news_company_link ncl
            JOIN news_item ni ON ni.id = ncl.news_item_id
            JOIN company  c  ON c.id  = ncl.company_id
            LEFT JOIN news_sentiment ns
                ON ns.news_item_id = ncl.news_item_id
               AND ns.company_id   = ncl.company_id
            WHERE ns.id IS NULL
              AND ni.text IS NOT NULL
            LIMIT :limit
        """)
        async with self._factory() as session:
            result = await session.execute(sql, {"limit": self._batch_size})
            return [dict(r._mapping) for r in result.all()]

    async def _load_aliases(self, company_ids: list[int]) -> dict[int, set[str]]:
        """Загружает имена компаний + алиасы для извлечения предложений."""
        async with self._factory() as session:
            rows = (await session.execute(
                select(Company.id, Company.name, CompanyAlias.alias)
                .outerjoin(CompanyAlias, CompanyAlias.company_id == Company.id)
                .where(Company.id.in_(company_ids))
            )).all()

        result: dict[int, set[str]] = {}
        for company_id, company_name, alias in rows:
            if company_id not in result:
                result[company_id] = {company_name}
            if alias:
                result[company_id].add(alias)
        return result

    async def _bulk_upsert(self, records: list[dict]) -> int:
        if not records:
            return 0
        async with self._factory() as session:
            stmt = pg_insert(NewsSentiment).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["news_item_id", "company_id"],
                set_={
                    "label":         stmt.excluded.label,
                    "score":         stmt.excluded.score,
                    "method":        stmt.excluded.method,
                    "risk_category": stmt.excluded.risk_category,
                    "analyzed_text": stmt.excluded.analyzed_text,
                },
            )
            await session.execute(stmt)
            await session.commit()
        return len(records)
