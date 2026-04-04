"""
SQLAlchemy 2.x ORM models — единственный источник правды для всех сервисов.
Схема управляется Liquibase миграциями в /db/changelog/.
"""
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Integer,
    LargeBinary, Numeric, String, Text, UniqueConstraint, Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from shared.db.session import Base

# Удобный алиас — timezone-aware datetime колонка
TZ = DateTime(timezone=True)


class Company(Base):
    __tablename__ = "company"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    inn: Mapped[str] = mapped_column(String(12), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_norm: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    aliases: Mapped[list["CompanyAlias"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    news_links: Mapped[list["NewsCompanyLink"]] = relationship(back_populates="company")
    user_links: Mapped[list["UserCompany"]] = relationship(back_populates="company")


class CompanyAlias(Base):
    __tablename__ = "company_alias"
    __table_args__ = (UniqueConstraint("company_id", "alias", name="uq_company_alias_company_alias"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("company.id", ondelete="CASCADE"), nullable=False)
    alias: Mapped[str] = mapped_column(Text, nullable=False)
    alias_norm: Mapped[str | None] = mapped_column(Text)
    type: Mapped[str | None] = mapped_column(Text)
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    company: Mapped["Company"] = relationship(back_populates="aliases")


class Source(Base):
    __tablename__ = "source"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    fetch_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    raw_items: Mapped[list["RawItem"]] = relationship(back_populates="source")
    news_items: Mapped[list["NewsItem"]] = relationship(back_populates="source")
    fetch_runs: Mapped[list["SourceFetchRun"]] = relationship(back_populates="source")


class RawItem(Base):
    __tablename__ = "raw_item"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_raw_item_source_external"),
        UniqueConstraint("source_id", "url", name="uq_raw_item_source_url"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("source.id", ondelete="CASCADE"), nullable=False)
    external_id: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(TZ, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    http_status: Mapped[int | None] = mapped_column(Integer)
    checksum: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    source: Mapped["Source"] = relationship(back_populates="raw_items")
    news_item: Mapped["NewsItem | None"] = relationship(back_populates="raw_item")


class NewsItem(Base):
    __tablename__ = "news_item"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("source.id", ondelete="CASCADE"), nullable=False)
    raw_item_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("raw_item.id", ondelete="SET NULL"))
    url: Mapped[str | None] = mapped_column(Text)
    canonical_url: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    lang: Mapped[str | None] = mapped_column(String(8))
    author: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(TZ)
    collected_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    url_hash: Mapped[str | None] = mapped_column(Text)
    text_hash: Mapped[str | None] = mapped_column(Text)
    simhash: Mapped[int | None] = mapped_column(BigInteger)
    text_tsv: Mapped[Any | None] = mapped_column(TSVECTOR)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    source: Mapped["Source"] = relationship(back_populates="news_items")
    raw_item: Mapped["RawItem | None"] = relationship(back_populates="news_item")
    company_links: Mapped[list["NewsCompanyLink"]] = relationship(back_populates="news_item")
    ner_result: Mapped["NewsNerResult | None"] = relationship(back_populates="news_item")


class NewsNerResult(Base):
    __tablename__ = "news_ner_result"
    __table_args__ = (UniqueConstraint("news_item_id", name="uq_news_ner_result_news_item"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    news_item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("news_item.id", ondelete="CASCADE"), nullable=False
    )
    entities: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(TZ, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    news_item: Mapped["NewsItem"] = relationship(back_populates="ner_result")


class NewsCompanyLink(Base):
    __tablename__ = "news_company_link"
    __table_args__ = (UniqueConstraint("news_item_id", "company_id", name="uq_news_company_link"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    news_item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("news_item.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("company.id", ondelete="CASCADE"), nullable=False)
    method: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    news_item: Mapped["NewsItem"] = relationship(back_populates="company_links")
    company: Mapped["Company"] = relationship(back_populates="news_links")


class SourceFetchRun(Base):
    __tablename__ = "source_fetch_run"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("source.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(TZ, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(TZ)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    error: Mapped[str | None] = mapped_column(Text)

    source: Mapped["Source"] = relationship(back_populates="fetch_runs")


class TaskQueue(Base):
    __tablename__ = "task_queue"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="new")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    run_after: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_by: Mapped[str | None] = mapped_column(Text)
    locked_at: Mapped[datetime | None] = mapped_column(TZ)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)


class UserCompany(Base):
    __tablename__ = "user_company"
    __table_args__ = (UniqueConstraint("user_id", "company_id", name="uq_user_company"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("company.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    user: Mapped["AppUser"] = relationship(back_populates="companies")
    company: Mapped["Company"] = relationship(back_populates="user_links")


class GigachatLinkLog(Base):
    __tablename__ = "gigachat_link_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    entities_sent: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    companies_count: Mapped[int] = mapped_column(Integer, nullable=False)
    mapping_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)


class CompanyReputationScore(Base):
    __tablename__ = "company_reputation_score"
    __table_args__ = (UniqueConstraint("company_id", name="uq_company_reputation_score"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("company.id", ondelete="CASCADE"), nullable=False
    )
    score: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    positive_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    negative_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    neutral_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    news_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    calculated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    company: Mapped["Company"] = relationship()


class CompanyReputationScoreHistory(Base):
    __tablename__ = "company_reputation_score_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("company.id", ondelete="CASCADE"), nullable=False
    )
    score: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    positive_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    negative_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    neutral_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    news_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    calculated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    company: Mapped["Company"] = relationship()


class NewsSentiment(Base):
    __tablename__ = "news_sentiment"
    __table_args__ = (UniqueConstraint("news_item_id", "company_id", name="uq_news_sentiment"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    news_item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("news_item.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("company.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False)
    method: Mapped[str] = mapped_column(Text, nullable=False)
    risk_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    analyzed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    news_item: Mapped["NewsItem"] = relationship()
    company: Mapped["Company"] = relationship()


class UserAlertSetting(Base):
    __tablename__ = "user_alert_setting"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_alert_setting"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False
    )
    score_threshold: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=40)
    negative_spike_factor: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False, default=2.0)
    negative_spike_min: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    user: Mapped["AppUser"] = relationship()


class AlertNotification(Base):
    __tablename__ = "alert_notification"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("company.id", ondelete="SET NULL"), nullable=True
    )
    alert_type: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    user: Mapped["AppUser"] = relationship()
    company: Mapped["Company | None"] = relationship()


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    account_type: Mapped[str] = mapped_column(Text, nullable=False)

    first_name: Mapped[str | None] = mapped_column(Text)
    last_name: Mapped[str | None] = mapped_column(Text)
    patronymic: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(20))

    company_name: Mapped[str | None] = mapped_column(Text)
    inn: Mapped[str | None] = mapped_column(String(12))
    ogrn: Mapped[str | None] = mapped_column(String(15))
    kpp: Mapped[str | None] = mapped_column(String(9))
    legal_address: Mapped[str | None] = mapped_column(Text)
    contact_person: Mapped[str | None] = mapped_column(Text)
    position: Mapped[str | None] = mapped_column(Text)

    is_email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email_verification_token: Mapped[str | None] = mapped_column(Text)
    email_verification_sent_at: Mapped[datetime | None] = mapped_column(TZ)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now(), nullable=False)

    companies: Mapped[list["UserCompany"]] = relationship(back_populates="user", cascade="all, delete-orphan")