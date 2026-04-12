"""
CompanyLinker — двухэтапный воркер для связывания NER-сущностей с компаниями.

Stage 1: rapidfuzz + pymorphy2 (лемматизация + нечёткий поиск).
Stage 2: GigaChat API — для сущностей, не найденных на Stage 1.

Запускается как фоновая задача, опрашивает news_ner_result
каждые LINKER_POLL_INTERVAL_SEC секунд.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import pymorphy3 as pymorphy2
from langchain_gigachat import GigaChat
from langchain_core.messages import HumanMessage, SystemMessage
from rapidfuzz import fuzz
from sqlalchemy import cast, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker

from analysis.repositories.news_company_link_repo import NewsCompanyLinkRepository
from shared.circuit_breaker import CircuitBreaker, CircuitOpenError
from shared.db.models import Company, CompanyAlias, GigachatLinkLog, NewsNerResult
from shared.logging import get_logger

logger = get_logger(__name__)

_MORPH = pymorphy2.MorphAnalyzer()
_METHOD_FUZZY = "fuzzy"
_METHOD_GIGACHAT = "gigachat"
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="linker")


# ── Нормализация ────────────────────────────────────────────────────────────

def _lemmatize(text: str) -> str:
    """Приводит каждое слово к нормальной форме (именительный падеж)."""
    words = re.sub(r"[^\w\s]", " ", text.lower()).split()
    return " ".join(
        _MORPH.parse(w)[0].normal_form for w in words if w
    )


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


# ── Stage 1: fuzzy matching ─────────────────────────────────────────────────

def _fuzzy_match(
    entity: str,
    company_index: dict[str, int],  # {norm_name: company_id}
    threshold: int,
) -> int | None:
    """
    Возвращает company_id если нашли достаточно похожее название, иначе None.
    Сравниваем лемматизированную сущность с лемматизированными названиями компаний.
    """
    lemma = _lemmatize(entity)
    best_id: int | None = None
    best_score = 0

    for name_norm, cid in company_index.items():
        score = fuzz.WRatio(lemma, name_norm)
        if score > best_score:
            best_score = score
            best_id = cid

    if best_score >= threshold:
        return best_id
    return None


# ── Stage 2: GigaChat matching ──────────────────────────────────────────────

_SYSTEM_PROMPT = """Ты эксперт по идентификации российских компаний в новостях.
Тебе дан список компаний из базы данных и список именованных сущностей, извлечённых NER-моделью из новостного текста.
Определи, какие сущности соответствуют каким компаниям.

Правила:
- Учитывай падежные формы: "Сбербанка" → "Сбербанк"
- Учитывай аббревиатуры: "ЦБ", "ЦБ РФ", "Центробанк" → "Банк России"
- Учитывай неполные названия: "Газпром нефть" → "ПАО Газпром нефть"
- Если сущность явно не является компанией из списка — верни null для неё
- Отвечай ТОЛЬКО валидным JSON, без пояснений"""

_USER_TEMPLATE = """Компании в базе данных:
{companies}

Сущности из новости: {entities}

Ответь строго в формате JSON: {{"сущность": company_id_или_null, ...}}
Пример: {{"ЦБ РФ": 2, "Набиуллина": null, "Сбер": 1}}"""


@dataclass
class GigaChatResult:
    mapping: dict[str, int | None]
    duration_ms: int
    error: str | None = None


async def _gigachat_match(
    llm: GigaChat,
    semaphore: asyncio.Semaphore,
    entities: list[str],
    companies: list[dict],   # [{id, name, aliases}]
    breaker: CircuitBreaker | None = None,
) -> GigaChatResult:
    """Отправляет запрос к GigaChat и возвращает GigaChatResult с маппингом и метаданными."""
    # Circuit breaker — мгновенный отказ если API лежит
    if breaker and not breaker.allow_request():
        retry = breaker.time_until_retry()
        logger.warning("gigachat_circuit_open", retry_after=f"{retry:.0f}s", entities_count=len(entities))
        return GigaChatResult(
            mapping={ent: None for ent in entities},
            duration_ms=0,
            error=f"Circuit breaker OPEN, retry after {retry:.0f}s",
        )

    companies_text = "\n".join(
        f"  {c['id']}. {c['name']}"
        + (f" (псевдонимы: {', '.join(c['aliases'])})" if c["aliases"] else "")
        for c in companies
    )
    prompt = _USER_TEMPLATE.format(
        companies=companies_text,
        entities=json.dumps(entities, ensure_ascii=False),
    )

    async with semaphore:
        t0 = time.monotonic()
        try:
            response = await asyncio.get_event_loop().run_in_executor(
                _executor,
                lambda: llm.invoke([
                    SystemMessage(content=_SYSTEM_PROMPT),
                    HumanMessage(content=prompt),
                ]),
            )
            duration_ms = int((time.monotonic() - t0) * 1000)
            raw = response.content.strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL)
            mapping = json.loads(raw)
            if breaker:
                breaker.record_success()
            return GigaChatResult(mapping=mapping, duration_ms=duration_ms)
        except Exception as e:
            duration_ms = int((time.monotonic() - t0) * 1000)
            error_msg = str(e)
            if breaker:
                breaker.record_failure()
            logger.warning("gigachat_match_failed", error=error_msg, entities=entities)
            return GigaChatResult(
                mapping={ent: None for ent in entities},
                duration_ms=duration_ms,
                error=error_msg,
            )


# ── Основной воркер ─────────────────────────────────────────────────────────

class CompanyLinker:
    def __init__(
        self,
        session_factory: async_sessionmaker,
        gigachat_api_key: str,
        gigachat_model: str = "GigaChat-2-Max",
        gigachat_concurrency: int = 2,
        gigachat_chunk_size: int = 30,
        poll_interval: int = 30,
        batch_size: int = 50,
        fuzzy_threshold: int = 88,
        confidence_fuzzy: float = 0.80,
        confidence_gigachat: float = 0.90,
        company_cache_ttl: int = 300,
    ) -> None:
        self._factory = session_factory
        self._api_key = gigachat_api_key
        self._model = gigachat_model
        self._gigachat_chunk_size = gigachat_chunk_size
        self._poll_interval = poll_interval
        self._batch_size = batch_size
        self._fuzzy_threshold = fuzzy_threshold
        self._confidence_fuzzy = confidence_fuzzy
        self._confidence_gigachat = confidence_gigachat
        self._company_cache_ttl = company_cache_ttl
        self._semaphore = asyncio.Semaphore(gigachat_concurrency)
        self._breaker = CircuitBreaker(
            name="gigachat-linker", failure_threshold=3, recovery_timeout=60.0,
        )
        self._llm: GigaChat | None = None
        self._task: asyncio.Task | None = None
        self._running = False
        self._company_cache: list[dict[str, Any]] | None = None
        self._company_cache_expires_at: float = 0.0

    async def start(self) -> None:
        if self._api_key:
            self._llm = GigaChat(
                credentials=self._api_key,
                scope="GIGACHAT_API_CORP",
                model=self._model,
                verify_ssl_certs=False,
                profanity_check=False,
                timeout=60,
                temperature=0.1,
            )
            logger.info("gigachat_initialized", model=self._model)
        else:
            logger.warning("gigachat_disabled", reason="GIGACHAT_API_KEY not set")

        self._running = True
        self._task = asyncio.create_task(self._loop(), name="company-linker")
        logger.info("company_linker_started", poll_interval=self._poll_interval)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("company_linker_stopped")

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._process_batch()
            except Exception:
                logger.error("linker_loop_error", exc_info=True)
            await asyncio.sleep(self._poll_interval)

    async def _process_batch(self) -> None:
        # Атомично берём батч и сразу помечаем как обработанные в одной транзакции.
        # Это исключает гонку: второй воркер не подхватит те же строки,
        # потому что processed_at уже выставлен до закрытия сессии.
        claimed: list[tuple[int, int, list[str]]] = []  # (ner_id, news_item_id, entities)

        async with self._factory() as session:
            rows = (await session.execute(
                select(NewsNerResult)
                .where(NewsNerResult.processed_at.is_(None))
                .where(NewsNerResult.entities != cast([], JSONB))
                .limit(self._batch_size)
                .with_for_update(skip_locked=True)
            )).scalars().all()

            if not rows:
                return

            # Извлекаем данные пока сессия открыта (ORM-объекты протухают после закрытия)
            claimed = [(r.id, r.news_item_id, list(r.entities or [])) for r in rows]
            ids = [r.id for r in rows]

            # Помечаем как обработанные в той же транзакции → атомарно "резервируем" строки
            await session.execute(
                update(NewsNerResult)
                .where(NewsNerResult.id.in_(ids))
                .values(processed_at=datetime.now(timezone.utc))
            )
            await session.commit()

        logger.info("linker_batch_start", count=len(claimed))

        # Загружаем все активные компании и их алиасы
        company_data = await self._load_companies()
        if not company_data:
            logger.info("linker_no_companies")
            return

        # Строим индекс для Stage 1
        company_index: dict[str, int] = {}
        for c in company_data:
            company_index[_lemmatize(c["name"])] = c["id"]
            for alias in c["aliases"]:
                company_index[_lemmatize(alias)] = c["id"]

        links: list[dict] = []

        # Stage 1: fuzzy — для каждой записи, трекаем unmatched per-news-item
        # и одновременно собираем глобальный дедуплицированный список уникальных сущностей.
        # dict используется как ordered-set (Python 3.7+ сохраняет порядок вставки).
        all_unique_unmatched: dict[str, None] = {}
        news_unmatched: list[tuple[int, int, list[str]]] = []  # (ner_id, news_item_id, unmatched)

        for ner_id, news_item_id, entities in claimed:
            unmatched: list[str] = []

            for entity in entities:
                cid = _fuzzy_match(entity, company_index, self._fuzzy_threshold)
                if cid is not None:
                    links.append({
                        "news_item_id": news_item_id,
                        "company_id":   cid,
                        "method":       _METHOD_FUZZY,
                        "confidence":   self._confidence_fuzzy,
                        "evidence":     {"matched_text": entity},
                    })
                else:
                    unmatched.append(entity)
                    all_unique_unmatched[entity] = None  # дедупликация

            if unmatched:
                news_unmatched.append((ner_id, news_item_id, unmatched))

        # Stage 2: GigaChat — один вызов на чанк уникальных сущностей.
        # Вместо 50 запросов (по одному на новость) делаем ceil(unique/30) запросов.
        # Результат — общий маппинг {entity: company_id}, который применяем ко всем новостям.
        entity_to_company: dict[str, int | None] = {}

        if news_unmatched and self._llm is not None:
            batch_id = uuid.uuid4()
            unique_entities = list(all_unique_unmatched.keys())
            chunks = [
                unique_entities[i : i + self._gigachat_chunk_size]
                for i in range(0, len(unique_entities), self._gigachat_chunk_size)
            ]
            logger.info(
                "gigachat_chunks",
                unique_entities=len(unique_entities),
                chunks=len(chunks),
                batch_id=str(batch_id),
            )

            chunk_results = await asyncio.gather(
                *[_gigachat_match(self._llm, self._semaphore, chunk, company_data, self._breaker) for chunk in chunks],
                return_exceptions=True,
            )

            # Собираем маппинг и сохраняем лог каждого чанка
            log_entries: list[GigachatLinkLog] = []
            for idx, (chunk, result) in enumerate(zip(chunks, chunk_results)):
                if isinstance(result, Exception):
                    log_entries.append(GigachatLinkLog(
                        batch_id=batch_id,
                        chunk_index=idx,
                        entities_sent=chunk,
                        companies_count=len(company_data),
                        mapping_result=None,
                        model=self._model,
                        error=str(result),
                        duration_ms=None,
                    ))
                else:
                    entity_to_company.update(result.mapping)
                    log_entries.append(GigachatLinkLog(
                        batch_id=batch_id,
                        chunk_index=idx,
                        entities_sent=chunk,
                        companies_count=len(company_data),
                        mapping_result=result.mapping,
                        model=self._model,
                        error=result.error,
                        duration_ms=result.duration_ms,
                    ))

            if log_entries:
                async with self._factory() as session:
                    session.add_all(log_entries)
                    await session.commit()
                logger.info("gigachat_logs_saved", count=len(log_entries))

            # Применяем маппинг ко всем новостям батча.
            # Валидируем company_id — GigaChat иногда возвращает ID которых нет в списке.
            valid_company_ids = {c["id"] for c in company_data}
            hallucinated = 0

            for ner_id, news_item_id, unmatched in news_unmatched:
                for entity in unmatched:
                    cid = entity_to_company.get(entity)
                    if cid is None:
                        continue
                    if int(cid) not in valid_company_ids:
                        hallucinated += 1
                        logger.warning(
                            "gigachat_hallucinated_id",
                            entity=entity,
                            company_id=cid,
                        )
                        continue
                    links.append({
                        "news_item_id": news_item_id,
                        "company_id":   int(cid),
                        "method":       _METHOD_GIGACHAT,
                        "confidence":   self._confidence_gigachat,
                        "evidence":     {"matched_text": entity},
                    })

            if hallucinated:
                logger.warning("gigachat_hallucinations_skipped", count=hallucinated)

        # Сохраняем ссылки
        if links:
            async with self._factory() as session:
                repo = NewsCompanyLinkRepository(session)
                saved = await repo.bulk_upsert(links)
            logger.info("linker_links_saved", saved=saved, candidates=len(links))

        logger.info("linker_batch_done", processed=len(claimed))

    async def _load_companies(self) -> list[dict[str, Any]]:
        """
        Загружает активные компании с алиасами одним JOIN-запросом.
        Результат кешируется на company_cache_ttl секунд — список компаний
        меняется редко, нет смысла ходить в БД на каждый батч.
        """
        now = time.monotonic()
        if self._company_cache is not None and now < self._company_cache_expires_at:
            return self._company_cache

        async with self._factory() as session:
            rows = (await session.execute(
                select(Company.id, Company.name, CompanyAlias.alias)
                .outerjoin(CompanyAlias, CompanyAlias.company_id == Company.id)
                .where(Company.is_active.is_(True))
                .order_by(Company.id)
            )).all()

        # Группируем alias-строки по company_id
        companies: dict[int, dict[str, Any]] = {}
        for company_id, company_name, alias in rows:
            if company_id not in companies:
                companies[company_id] = {"id": company_id, "name": company_name, "aliases": []}
            if alias is not None:
                companies[company_id]["aliases"].append(alias)

        self._company_cache = list(companies.values())
        self._company_cache_expires_at = now + self._company_cache_ttl
        logger.debug(
            "company_cache_refreshed",
            count=len(self._company_cache),
            ttl=self._company_cache_ttl,
        )
        return self._company_cache

    def invalidate_company_cache(self) -> None:
        """Принудительно сбрасывает кэш — вызывается при добавлении компании."""
        self._company_cache = None
        self._company_cache_expires_at = 0.0

