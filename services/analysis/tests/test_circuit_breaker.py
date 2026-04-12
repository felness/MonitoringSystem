"""
Поведенческие тесты Circuit Breaker.

Запуск:
    pytest services/analysis/tests/test_circuit_breaker.py -v
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).parent.parent.parent.parent / "shared"
sys.path.insert(0, str(ROOT))

from shared.circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState


# ── Вспомогательная фабрика ──────────────────────────────────────────────────

def make_breaker(threshold: int = 3, recovery: float = 60.0) -> CircuitBreaker:
    return CircuitBreaker(
        name="test",
        failure_threshold=threshold,
        recovery_timeout=recovery,
    )


# ── Начальное состояние ───────────────────────────────────────────────────────

class TestInitialState:
    def test_starts_closed(self):
        b = make_breaker()
        assert b.state == CircuitState.CLOSED

    def test_allows_requests_initially(self):
        b = make_breaker()
        assert b.allow_request() is True

    def test_time_until_retry_is_zero_when_closed(self):
        b = make_breaker()
        assert b.time_until_retry() == 0.0


# ── CLOSED → OPEN ─────────────────────────────────────────────────────────────

class TestClosedToOpen:
    def test_opens_after_threshold_failures(self):
        b = make_breaker(threshold=3)
        b.record_failure()
        assert b.state == CircuitState.CLOSED
        b.record_failure()
        assert b.state == CircuitState.CLOSED
        b.record_failure()
        assert b.state == CircuitState.OPEN

    def test_blocks_requests_when_open(self):
        b = make_breaker(threshold=2)
        b.record_failure()
        b.record_failure()
        assert b.allow_request() is False

    def test_time_until_retry_positive_when_open(self):
        b = make_breaker(threshold=1, recovery=60.0)
        b.record_failure()
        assert b.time_until_retry() > 0

    def test_failure_count_increments(self):
        b = make_breaker(threshold=5)
        for _ in range(3):
            b.record_failure()
        assert b._failure_count == 3

    def test_threshold_one(self):
        b = make_breaker(threshold=1)
        b.record_failure()
        assert b.state == CircuitState.OPEN

    def test_success_resets_failure_count(self):
        b = make_breaker(threshold=3)
        b.record_failure()
        b.record_failure()
        b.record_success()
        assert b._failure_count == 0
        assert b.state == CircuitState.CLOSED

    def test_success_before_threshold_keeps_closed(self):
        b = make_breaker(threshold=3)
        b.record_failure()
        b.record_failure()
        b.record_success()
        b.record_failure()  # снова 1 после success
        assert b.state == CircuitState.CLOSED


# ── OPEN → HALF_OPEN ──────────────────────────────────────────────────────────

class TestOpenToHalfOpen:
    def test_transitions_to_half_open_after_timeout(self):
        b = make_breaker(threshold=1, recovery=0.05)
        b.record_failure()
        assert b.state == CircuitState.OPEN
        time.sleep(0.1)
        assert b.state == CircuitState.HALF_OPEN

    def test_allows_request_in_half_open(self):
        b = make_breaker(threshold=1, recovery=0.05)
        b.record_failure()
        time.sleep(0.1)
        assert b.allow_request() is True

    def test_time_until_retry_zero_after_recovery(self):
        b = make_breaker(threshold=1, recovery=0.05)
        b.record_failure()
        time.sleep(0.1)
        assert b.time_until_retry() == 0.0

    def test_does_not_transition_before_timeout(self):
        b = make_breaker(threshold=1, recovery=60.0)
        b.record_failure()
        assert b.state == CircuitState.OPEN  # не прошло 60 секунд


# ── HALF_OPEN → CLOSED / OPEN ────────────────────────────────────────────────

class TestHalfOpenTransitions:
    def _open_then_half_open(self, threshold=1, recovery=0.05) -> CircuitBreaker:
        b = make_breaker(threshold=threshold, recovery=recovery)
        b.record_failure()
        time.sleep(recovery * 2)
        _ = b.state  # триггерим переход
        return b

    def test_success_in_half_open_closes(self):
        b = self._open_then_half_open()
        assert b.state == CircuitState.HALF_OPEN
        b.record_success()
        assert b.state == CircuitState.CLOSED

    def test_failure_in_half_open_reopens(self):
        b = self._open_then_half_open()
        assert b.state == CircuitState.HALF_OPEN
        b.record_failure()
        assert b.state == CircuitState.OPEN

    def test_closed_after_half_open_success_allows_requests(self):
        b = self._open_then_half_open()
        b.record_success()
        assert b.allow_request() is True

    def test_failure_count_increments_in_half_open(self):
        b = self._open_then_half_open()
        prev_count = b._failure_count
        b.record_failure()
        assert b._failure_count == prev_count + 1


# ── Сброс и последовательные циклы ───────────────────────────────────────────

class TestMultipleCycles:
    def test_full_cycle_multiple_times(self):
        b = make_breaker(threshold=2, recovery=0.05)

        for cycle in range(3):
            # CLOSED → OPEN
            b.record_failure()
            b.record_failure()
            assert b.state == CircuitState.OPEN, f"cycle {cycle}: should be OPEN"

            # OPEN → HALF_OPEN → CLOSED
            time.sleep(0.1)
            assert b.state == CircuitState.HALF_OPEN
            b.record_success()
            assert b.state == CircuitState.CLOSED

    def test_reopen_after_half_open_fail_then_recover(self):
        b = make_breaker(threshold=1, recovery=0.05)
        b.record_failure()             # → OPEN
        time.sleep(0.1)               # → HALF_OPEN
        b.record_failure()             # → OPEN again
        assert b.state == CircuitState.OPEN
        time.sleep(0.1)               # → HALF_OPEN again
        b.record_success()             # → CLOSED
        assert b.state == CircuitState.CLOSED


# ── Thread safety (базовая проверка) ─────────────────────────────────────────

class TestThreadSafety:
    def test_concurrent_failures_do_not_corrupt_state(self):
        import threading

        b = make_breaker(threshold=10, recovery=60.0)
        threads = [
            threading.Thread(target=b.record_failure)
            for _ in range(20)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # После 20 failures должен быть OPEN (>= threshold=10)
        assert b.state == CircuitState.OPEN
        assert b._failure_count >= 10

    def test_concurrent_reads_consistent(self):
        import threading

        b = make_breaker(threshold=1, recovery=0.05)
        b.record_failure()
        results: list[bool] = []

        def check():
            results.append(b.allow_request())

        threads = [threading.Thread(target=check) for _ in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Все запросы должны быть отклонены пока OPEN (не прошло recovery_timeout)
        assert all(r is False for r in results)


# ── CircuitOpenError ──────────────────────────────────────────────────────────

class TestCircuitOpenError:
    def test_error_has_name_and_retry(self):
        b = make_breaker(threshold=1, recovery=30.0)
        b.record_failure()
        err = CircuitOpenError(name="test", retry_after=30.0)
        assert err.name == "test"
        assert err.retry_after == 30.0
        assert "30" in str(err)

    def test_error_is_exception(self):
        err = CircuitOpenError(name="x", retry_after=0.0)
        assert isinstance(err, Exception)
