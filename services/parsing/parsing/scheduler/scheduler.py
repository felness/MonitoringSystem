from __future__ import annotations

from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from parsing.parsers.registry import SUPPORTED_TYPES
from parsing.repositories.parsing_repos import SourceRepository
from parsing.services.fetch_service import FetchService
from shared.db.session import db_session
from shared.logging import get_logger

logger = get_logger(__name__)


class FetchScheduler:
    def __init__(self, session_factory, fetch_service: FetchService, sync_interval_sec: int = 120) -> None:
        self._factory = session_factory
        self._fetch_service = fetch_service
        self._sync_interval = sync_interval_sec
        self._registered: dict[int, int] = {}  # source_id → interval_sec

        self._scheduler = AsyncIOScheduler(
            job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 60},
            timezone="UTC",
        )

    async def start(self) -> None:
        await self._sync_sources()
        self._scheduler.add_job(
            self._sync_sources,
            IntervalTrigger(seconds=self._sync_interval),
            id="__sync__",
            replace_existing=True,
        )
        self._scheduler.start()
        logger.info("scheduler_started", jobs=len(self._registered))

    async def stop(self) -> None:
        self._scheduler.shutdown(wait=False)
        logger.info("scheduler_stopped")

    async def _sync_sources(self) -> None:
        try:
            async with db_session(self._factory) as session:
                sources = await SourceRepository(session).list_active()
        except Exception as exc:
            logger.error("sync_failed", error=str(exc))
            return

        active_ids = {s.id for s in sources if s.type in SUPPORTED_TYPES}

        for sid in list(self._registered):
            if sid not in active_ids:
                self._remove(sid)

        for source in sources:
            if source.type not in SUPPORTED_TYPES:
                continue
            if self._registered.get(source.id) != source.fetch_interval_sec:
                self._upsert(source.id, source.fetch_interval_sec)

        logger.debug("sync_done", active=len(active_ids), scheduled=len(self._registered))

    def _job_id(self, source_id: int) -> str:
        return f"fetch_{source_id}"

    def _upsert(self, source_id: int, interval_sec: int) -> None:
        self._scheduler.add_job(
            self._run,
            IntervalTrigger(seconds=interval_sec),
            id=self._job_id(source_id),
            args=[source_id],
            replace_existing=True,
            next_run_time=datetime.now(timezone.utc),
        )
        self._registered[source_id] = interval_sec
        logger.info("job_upserted", source_id=source_id, interval_sec=interval_sec)

    def _remove(self, source_id: int) -> None:
        job = self._scheduler.get_job(self._job_id(source_id))
        if job:
            job.remove()
        self._registered.pop(source_id, None)
        logger.info("job_removed", source_id=source_id)

    async def _run(self, source_id: int) -> None:
        logger.info("job_start", source_id=source_id)
        try:
            stats = await self._fetch_service.run_source(source_id)
            logger.info("job_done", source_id=source_id, **stats)
        except Exception as exc:
            logger.error("job_error", source_id=source_id, error=str(exc), exc_info=True)
