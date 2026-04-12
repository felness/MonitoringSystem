"""
Kafka topics и схемы сообщений.
Единственный источник правды для всех сервисов-продьюсеров и консьюмеров.
"""
from datetime import datetime
from pydantic import BaseModel


# ── Topic names ────────────────────────────────────────────────────────────

class Topics:
    # parsing → analysis: батч из 100 id спаршенных новостей
    PARSED_NEWS = "parsed_news"

    # analysis → alerting: скор по компании после обработки батча
    RISK_SCORES = "risk_scores"


# ── Message schemas ────────────────────────────────────────────────────────

class ParsedNewsBatch(BaseModel):
    """
    Сообщение в топик parsed_news.
    Содержит id новостей — analysis сам достаёт текст из PostgreSQL.
    """
    news_item_ids: list[int]
    batch_size: int
    produced_at: datetime


class RiskScoreEvent(BaseModel):
    """
    Сообщение в топик risk_scores.
    Публикуется после скоринга батча новостей по одной компании.
    """
    company_id: int
    news_item_id: int
    score: float              # 0.0 – 1.0, итоговый репутационный скор
    risk_level: str           # low / medium / high / critical
    method: str               # ner / keyword / combined
    confidence: float         # 0.0 – 1.0
    evidence: dict
    scored_at: datetime
