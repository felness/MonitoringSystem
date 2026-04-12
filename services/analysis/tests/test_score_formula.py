"""
Юнит-тесты формулы расчёта репутационного скора.

Запуск:
    pytest services/analysis/tests/test_score_formula.py -v
"""
from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from analysis.workers.score_calculator import (
    _calculate_score,
    _risk_multiplier,
    _source_weight,
    _time_decay,
)

NOW = datetime.now(timezone.utc)


# ── _source_weight ────────────────────────────────────────────────────────────

class TestSourceWeight:
    def test_rss(self):
        assert _source_weight("rss") == 1.0

    def test_html(self):
        assert _source_weight("html") == 1.0

    def test_telegram(self):
        assert _source_weight("telegram") == 0.7

    def test_unknown_returns_default(self):
        assert _source_weight("twitter") == 0.5
        assert _source_weight("") == 0.5


# ── _risk_multiplier ──────────────────────────────────────────────────────────

class TestRiskMultiplier:
    def test_positive_always_one(self):
        for cat in ["legal", "financial", "reputational", "operational", "none", None]:
            assert _risk_multiplier("positive", cat) == 1.0

    def test_neutral_always_one(self):
        assert _risk_multiplier("neutral", "legal") == 1.0

    def test_negative_legal(self):
        assert _risk_multiplier("negative", "legal") == 1.4

    def test_negative_financial(self):
        assert _risk_multiplier("negative", "financial") == 1.3

    def test_negative_reputational(self):
        assert _risk_multiplier("negative", "reputational") == 1.2

    def test_negative_operational(self):
        assert _risk_multiplier("negative", "operational") == 1.1

    def test_negative_none(self):
        assert _risk_multiplier("negative", "none") == 1.0

    def test_negative_null_category(self):
        assert _risk_multiplier("negative", None) == 1.0

    def test_negative_unknown_category(self):
        assert _risk_multiplier("negative", "unknown_xyz") == 1.0


# ── _time_decay ───────────────────────────────────────────────────────────────

class TestTimeDecay:
    def test_published_now_is_one(self):
        decay = _time_decay(NOW, NOW, window_days=30)
        assert pytest.approx(decay, abs=1e-6) == 1.0

    def test_published_30_days_ago(self):
        past = NOW - timedelta(days=30)
        decay = _time_decay(past, NOW, window_days=30)
        expected = math.exp(-1.0)
        assert pytest.approx(decay, rel=1e-5) == expected

    def test_published_at_none_returns_05(self):
        decay = _time_decay(None, NOW, window_days=30)
        assert decay == 0.5

    def test_decay_monotonically_decreasing(self):
        decays = [
            _time_decay(NOW - timedelta(days=d), NOW, window_days=30)
            for d in [0, 5, 10, 20, 30]
        ]
        assert all(decays[i] >= decays[i + 1] for i in range(len(decays) - 1))

    def test_large_window_slower_decay(self):
        past = NOW - timedelta(days=15)
        d30 = _time_decay(past, NOW, window_days=30)
        d90 = _time_decay(past, NOW, window_days=90)
        assert d90 > d30   # медленнее затухает при большем окне


# ── _calculate_score — базовые случаи ────────────────────────────────────────

def _make_row(
    label: str,
    source_type: str = "rss",
    confidence: float = 1.0,
    risk_category: str | None = None,
    days_ago: float = 0,
) -> dict:
    return {
        "label":         label,
        "source_type":   source_type,
        "confidence":    confidence,
        "risk_category": risk_category,
        "published_at":  NOW - timedelta(days=days_ago),
    }


class TestCalculateScore:

    def test_no_rows_returns_50(self):
        result = _calculate_score([], window_days=30)
        assert result["score"] == 50.0
        assert result["news_count"] == 0

    def test_all_positive_near_100(self):
        rows = [_make_row("positive") for _ in range(5)]
        result = _calculate_score(rows, window_days=30)
        assert result["score"] > 90
        assert result["positive_count"] == 5
        assert result["negative_count"] == 0
        assert result["neutral_count"] == 0

    def test_all_negative_near_0(self):
        rows = [_make_row("negative") for _ in range(5)]
        result = _calculate_score(rows, window_days=30)
        assert result["score"] < 10

    def test_all_neutral_is_50(self):
        rows = [_make_row("neutral") for _ in range(5)]
        result = _calculate_score(rows, window_days=30)
        assert result["score"] == pytest.approx(50.0, abs=0.1)

    def test_score_bounded_0_100(self):
        rows = [_make_row("negative", risk_category="legal") for _ in range(20)]
        result = _calculate_score(rows, window_days=30)
        assert 0.0 <= result["score"] <= 100.0

    def test_balanced_positive_negative(self):
        rows = [_make_row("positive"), _make_row("negative")]
        result = _calculate_score(rows, window_days=30)
        assert pytest.approx(result["score"], abs=1.0) == 50.0

    def test_counts_correct(self):
        rows = [
            _make_row("positive"),
            _make_row("positive"),
            _make_row("neutral"),
            _make_row("negative"),
        ]
        result = _calculate_score(rows, window_days=30)
        assert result["positive_count"] == 2
        assert result["neutral_count"] == 1
        assert result["negative_count"] == 1
        assert result["news_count"] == 4


# ── _calculate_score — влияние факторов ──────────────────────────────────────

class TestScoreFactors:

    def test_telegram_lower_weight_than_rss(self):
        # При одной записи weight сокращается: raw = -1 × w / w = -1 всегда.
        # Нужен «якорь» — фиксированная positive-запись, чтобы видеть разницу весов.
        # RSS-negative тянет скор ниже сильнее, чем TG-negative (source_weight 1.0 vs 0.7).
        anchor = _make_row("positive", source_type="rss", confidence=0.5)
        rss_neg = [_make_row("negative", source_type="rss"),      anchor]
        tg_neg  = [_make_row("negative", source_type="telegram"),  anchor]
        score_rss = _calculate_score(rss_neg, window_days=30)["score"]
        score_tg  = _calculate_score(tg_neg,  window_days=30)["score"]
        assert score_rss < score_tg

    def test_recent_news_more_impact_than_old(self):
        # Якорь с фиксированным весом позволяет увидеть разницу time_decay.
        # Свежая negative-запись имеет бо́льший decay → сильнее тянет скор вниз.
        anchor     = _make_row("positive", confidence=0.5)
        recent_neg = [_make_row("negative", days_ago=1),  anchor]
        old_neg    = [_make_row("negative", days_ago=25), anchor]
        score_recent = _calculate_score(recent_neg, window_days=30)["score"]
        score_old    = _calculate_score(old_neg,    window_days=30)["score"]
        assert score_recent < score_old

    def test_legal_risk_amplifies_negative(self):
        # Якорь нужен по той же причине: risk_multiplier меняет вес, но не raw=-1.
        anchor    = _make_row("positive", confidence=0.5)
        plain_neg = [_make_row("negative", risk_category=None),    anchor]
        legal_neg = [_make_row("negative", risk_category="legal"),  anchor]
        score_plain = _calculate_score(plain_neg, window_days=30)["score"]
        score_legal = _calculate_score(legal_neg, window_days=30)["score"]
        assert score_legal < score_plain

    def test_risk_multiplier_order(self):
        """legal > financial > reputational > operational > none."""
        scores = []
        for cat in ["legal", "financial", "reputational", "operational", "none"]:
            rows = [_make_row("negative", risk_category=cat)]
            scores.append(_calculate_score(rows, window_days=30)["score"])
        assert all(scores[i] <= scores[i + 1] for i in range(len(scores) - 1))

    def test_low_confidence_less_impact(self):
        # Якорь: при одной записи confidence сокращается в числителе и знаменателе.
        # С якорем: high_conf тянет скор ниже сильнее (вес 1.0 vs 0.3 на фоне anchor=0.5).
        anchor    = _make_row("positive", confidence=0.5)
        high_conf = [_make_row("negative", confidence=1.0), anchor]
        low_conf  = [_make_row("negative", confidence=0.3), anchor]
        score_high = _calculate_score(high_conf, window_days=30)["score"]
        score_low  = _calculate_score(low_conf,  window_days=30)["score"]
        assert score_high < score_low

    def test_mixed_score_formula_manual(self):
        """Ручная проверка формулы на одной positive+neutral записи."""
        rows = [
            _make_row("positive", source_type="rss", confidence=1.0, days_ago=0),
            _make_row("neutral",  source_type="rss", confidence=1.0, days_ago=0),
        ]
        result = _calculate_score(rows, window_days=30)
        # positive: w=1.0*1.0*1.0*1.0=1.0, val=+1 → contrib=+1.0
        # neutral:  w=1.0*1.0*1.0*1.0=1.0, val=0  → contrib=0.0
        # raw = 1.0/2.0 = 0.5 → score = (0.5+1)/2*100 = 75.0
        assert result["score"] == pytest.approx(75.0, abs=0.5)
