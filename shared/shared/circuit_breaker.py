"""
Circuit Breaker для внешних API (GigaChat и пр.).

Три состояния:
  CLOSED  — нормальная работа, запросы проходят.
  OPEN    — API недоступен, запросы отклоняются мгновенно.
  HALF_OPEN — пробный запрос, если успешен → CLOSED, иначе → OPEN.

Переход CLOSED → OPEN: failure_threshold последовательных ошибок.
Переход OPEN → HALF_OPEN: через recovery_timeout секунд.
Переход HALF_OPEN → CLOSED: успешный запрос.
Переход HALF_OPEN → OPEN: неуспешный запрос.

Использование:
    breaker = CircuitBreaker(name="gigachat", failure_threshold=3, recovery_timeout=60)

    async def call_api():
        if not breaker.allow_request():
            raise CircuitOpenError("gigachat circuit is OPEN")
        try:
            result = await do_request()
            breaker.record_success()
            return result
        except Exception as e:
            breaker.record_failure()
            raise
"""
from __future__ import annotations

import time
from enum import Enum
from threading import Lock

from shared.logging import get_logger

logger = get_logger(__name__)


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    """Вызов отклонён — circuit breaker в состоянии OPEN."""

    def __init__(self, name: str, retry_after: float):
        self.name = name
        self.retry_after = retry_after
        super().__init__(
            f"Circuit breaker '{name}' is OPEN. Retry after {retry_after:.0f}s"
        )


class CircuitBreaker:
    """Thread-safe / async-safe Circuit Breaker (статус хранится в памяти)."""

    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 3,
        recovery_timeout: float = 60.0,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: float = 0.0
        self._lock = Lock()

    @property
    def state(self) -> CircuitState:
        with self._lock:
            return self._effective_state()

    def allow_request(self) -> bool:
        """Можно ли выполнить запрос? Если OPEN и timeout истёк → HALF_OPEN."""
        with self._lock:
            st = self._effective_state()
            if st == CircuitState.CLOSED:
                return True
            if st == CircuitState.HALF_OPEN:
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            prev = self._state
            self._failure_count = 0
            self._state = CircuitState.CLOSED
            if prev != CircuitState.CLOSED:
                logger.info(
                    "circuit_breaker_closed",
                    name=self.name,
                    previous=prev.value,
                )

    def record_failure(self) -> None:
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.monotonic()

            if self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                logger.warning(
                    "circuit_breaker_reopened",
                    name=self.name,
                    failure_count=self._failure_count,
                )
            elif (
                self._state == CircuitState.CLOSED
                and self._failure_count >= self.failure_threshold
            ):
                self._state = CircuitState.OPEN
                logger.warning(
                    "circuit_breaker_opened",
                    name=self.name,
                    failure_count=self._failure_count,
                    recovery_timeout=self.recovery_timeout,
                )

    def time_until_retry(self) -> float:
        """Секунд до возможной попытки (0 если можно пробовать)."""
        with self._lock:
            if self._effective_state() != CircuitState.OPEN:
                return 0.0
            elapsed = time.monotonic() - self._last_failure_time
            return max(0.0, self.recovery_timeout - elapsed)

    # ── internal ────────────────────────────────────────────────────────

    def _effective_state(self) -> CircuitState:
        """Вычисляет текущее состояние с учётом recovery_timeout (без блокировки)."""
        if self._state == CircuitState.OPEN:
            elapsed = time.monotonic() - self._last_failure_time
            if elapsed >= self.recovery_timeout:
                self._state = CircuitState.HALF_OPEN
                logger.info(
                    "circuit_breaker_half_open",
                    name=self.name,
                    elapsed=f"{elapsed:.1f}s",
                )
        return self._state
