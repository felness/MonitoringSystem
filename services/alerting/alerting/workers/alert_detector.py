"""
AlertDetector — фоновый воркер обнаружения репутационных угроз.

Проверки каждые ALERT_POLL_INTERVAL_SEC секунд:
  1. score_drop   — скор компании упал ниже порога пользователя (default 40)
  2. negative_spike — кол-во негативных новостей за 24ч превышает
                      среднесуточное за предыдущие 7 дней * factor (default 2x)
                      и при этом >= negative_spike_min (default 3)

Дедупликация: одно уведомление на (user, company, alert_type) за 24 часа.
При создании алерта дополнительно отправляется email на адрес пользователя.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from alerting.channels.email import EmailChannel
from shared.logging import get_logger

logger = get_logger(__name__)


class AlertDetector:
    def __init__(
        self,
        session_factory: async_sessionmaker,
        poll_interval: int = 300,
        email_channel: EmailChannel | None = None,
        ws_manager=None,
    ) -> None:
        self._factory = session_factory
        self._poll_interval = poll_interval
        self._email = email_channel
        self._ws = ws_manager
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="alert-detector")
        logger.info("alert_detector_started", poll_interval=self._poll_interval)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("alert_detector_stopped")

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._run_checks()
            except Exception:
                logger.error("alert_detector_error", exc_info=True)
            await asyncio.sleep(self._poll_interval)

    async def _run_checks(self) -> None:
        async with self._factory() as session:
            await self._check_score_drops(session)
            await self._check_negative_spikes(session)
            await session.commit()

    async def _check_score_drops(self, session) -> None:
        """
        Для каждого пользователя с активными настройками:
        если текущий скор компании < score_threshold — создать уведомление
        (не чаще одного раза в 24ч на пару user+company).
        """
        sql = text("""
            WITH user_companies AS (
                SELECT
                    uc.user_id,
                    uc.company_id,
                    c.name        AS company_name,
                    crs.score     AS current_score,
                    uas.score_threshold,
                    uas.is_enabled,
                    au.email      AS user_email
                FROM user_company uc
                JOIN company c ON c.id = uc.company_id AND c.is_active = true
                JOIN company_reputation_score crs ON crs.company_id = uc.company_id
                JOIN user_alert_setting uas ON uas.user_id = uc.user_id
                JOIN app_user au ON au.id = uc.user_id
                WHERE uas.is_enabled = true
                  AND crs.score < uas.score_threshold
            ),
            recent_alerts AS (
                SELECT user_id, company_id
                FROM alert_notification
                WHERE alert_type = 'score_drop'
                  AND created_at >= NOW() - INTERVAL '24 hours'
            )
            SELECT uc.*
            FROM user_companies uc
            LEFT JOIN recent_alerts ra
                ON ra.user_id = uc.user_id AND ra.company_id = uc.company_id
            WHERE ra.user_id IS NULL
        """)
        result = await session.execute(sql)
        rows = result.all()

        for row in rows:
            title = f"Низкий репутационный скор: {row.company_name}"
            message = (
                f"Репутационный скор компании \u00ab{row.company_name}\u00bb "
                f"упал до {float(row.current_score):.1f} "
                f"(порог: {float(row.score_threshold):.0f}). "
                "Рекомендуем проверить последние новости."
            )

            insert_sql = text("""
                INSERT INTO alert_notification
                    (user_id, company_id, alert_type, title, message)
                VALUES
                    (:user_id, :company_id, 'score_drop',
                     :title, :message)
            """)
            await session.execute(insert_sql, {
                "user_id": row.user_id,
                "company_id": row.company_id,
                "title": title,
                "message": message,
            })
            logger.info(
                "alert_created",
                alert_type="score_drop",
                user_id=row.user_id,
                company=row.company_name,
                score=float(row.current_score),
            )

            # Отправка email
            if self._email:
                await self._email.send_alert(
                    user_email=row.user_email,
                    alert_type="score_drop",
                    title=title,
                    message=message,
                    company_name=row.company_name,
                )

            # WebSocket push
            if self._ws:
                await self._ws.send_alert(
                    user_id=row.user_id,
                    alert_type="score_drop",
                    title=title,
                    message=message,
                    company_name=row.company_name,
                    company_id=row.company_id,
                )

    async def _check_negative_spikes(self, session) -> None:
        """
        Для каждого пользователя:
        если кол-во негативных новостей за последние 24ч >= factor * avg_per_day_7d
        и >= negative_spike_min — уведомление (не чаще 1 раза в 24ч).
        """
        sql = text("""
            WITH neg_24h AS (
                SELECT
                    ncl.company_id,
                    COUNT(*) AS cnt_24h
                FROM news_sentiment ns
                JOIN news_company_link ncl
                    ON ncl.news_item_id = ns.news_item_id
                   AND ncl.company_id   = ns.company_id
                JOIN news_item ni ON ni.id = ns.news_item_id
                WHERE ns.label = 'negative'
                  AND ni.published_at >= NOW() - INTERVAL '24 hours'
                GROUP BY ncl.company_id
            ),
            neg_7d AS (
                SELECT
                    ncl.company_id,
                    COUNT(*) / 7.0 AS avg_per_day
                FROM news_sentiment ns
                JOIN news_company_link ncl
                    ON ncl.news_item_id = ns.news_item_id
                   AND ncl.company_id   = ns.company_id
                JOIN news_item ni ON ni.id = ns.news_item_id
                WHERE ns.label = 'negative'
                  AND ni.published_at >= NOW() - INTERVAL '8 days'
                  AND ni.published_at <  NOW() - INTERVAL '1 day'
                GROUP BY ncl.company_id
            ),
            user_companies AS (
                SELECT
                    uc.user_id,
                    uc.company_id,
                    c.name             AS company_name,
                    n24.cnt_24h,
                    COALESCE(n7.avg_per_day, 0) AS avg_per_day,
                    uas.negative_spike_factor,
                    uas.negative_spike_min,
                    uas.is_enabled,
                    au.email           AS user_email
                FROM user_company uc
                JOIN company c ON c.id = uc.company_id AND c.is_active = true
                JOIN neg_24h n24 ON n24.company_id = uc.company_id
                LEFT JOIN neg_7d n7 ON n7.company_id = uc.company_id
                JOIN user_alert_setting uas ON uas.user_id = uc.user_id
                JOIN app_user au ON au.id = uc.user_id
                WHERE uas.is_enabled = true
                  AND n24.cnt_24h >= uas.negative_spike_min
                  AND (
                    avg_per_day = 0
                    OR n24.cnt_24h >= uas.negative_spike_factor * n7.avg_per_day
                  )
            ),
            recent_alerts AS (
                SELECT user_id, company_id
                FROM alert_notification
                WHERE alert_type = 'negative_spike'
                  AND created_at >= NOW() - INTERVAL '24 hours'
            )
            SELECT uc.*
            FROM user_companies uc
            LEFT JOIN recent_alerts ra
                ON ra.user_id = uc.user_id AND ra.company_id = uc.company_id
            WHERE ra.user_id IS NULL
        """)
        result = await session.execute(sql)
        rows = result.all()

        for row in rows:
            title = f"Всплеск негативных новостей: {row.company_name}"
            message = (
                f"За последние 24 часа зафиксировано {row.cnt_24h} негативных "
                f"упоминаний компании \u00ab{row.company_name}\u00bb \u2014 "
                f"в {float(row.negative_spike_factor):.0f}x выше обычного. "
                "Рекомендуем проверить источники."
            )

            insert_sql = text("""
                INSERT INTO alert_notification
                    (user_id, company_id, alert_type, title, message)
                VALUES
                    (:user_id, :company_id, 'negative_spike',
                     :title, :message)
            """)
            await session.execute(insert_sql, {
                "user_id": row.user_id,
                "company_id": row.company_id,
                "title": title,
                "message": message,
            })
            logger.info(
                "alert_created",
                alert_type="negative_spike",
                user_id=row.user_id,
                company=row.company_name,
                cnt_24h=row.cnt_24h,
            )

            # Отправка email
            if self._email:
                await self._email.send_alert(
                    user_email=row.user_email,
                    alert_type="negative_spike",
                    title=title,
                    message=message,
                    company_name=row.company_name,
                )

            # WebSocket push
            if self._ws:
                await self._ws.send_alert(
                    user_id=row.user_id,
                    alert_type="negative_spike",
                    title=title,
                    message=message,
                    company_name=row.company_name,
                    company_id=row.company_id,
                )
