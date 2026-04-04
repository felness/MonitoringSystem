from datetime import datetime

from pydantic import BaseModel


class SentimentStats(BaseModel):
    score: float | None
    positive_count: int
    negative_count: int
    neutral_count: int
    news_count: int
    calculated_at: datetime | None


class MonitoringCompany(BaseModel):
    company_id: int
    inn: str
    name: str
    sentiment: SentimentStats

    model_config = {"from_attributes": True}


class NewsItemSentiment(BaseModel):
    news_item_id: int
    title: str | None
    url: str | None
    published_at: datetime | None
    source_name: str
    source_type: str
    label: str
    confidence: float
    risk_category: str | None
    analyzed_text: str | None


class MonitoringCompanyDetail(BaseModel):
    company_id: int
    inn: str
    name: str
    sentiment: SentimentStats
    recent_news: list[NewsItemSentiment]


class ScoreHistoryPoint(BaseModel):
    calculated_at: datetime
    score: float
    positive_count: int
    negative_count: int
    neutral_count: int
    news_count: int


class ReportRequest(BaseModel):
    window_days: int = 7


class ReportResponse(BaseModel):
    company_id: int
    company_name: str
    summary: str
    generated_at: datetime
