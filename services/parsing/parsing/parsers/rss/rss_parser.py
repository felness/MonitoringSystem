"""
RSS/Atom feed parser — httpx + lxml/BeautifulSoup.

source.config keys:
    urls             : list[str]   — RSS feed URLs
    follow_links     : bool        — fetch article pages for full text (default: True)
    title_sel        : str | None  — CSS selector for article title (if follow_links)
    text_sel         : str | None  — CSS selector for article body  (if follow_links)
    date_sel         : str | None  — CSS selector for date element  (if follow_links)
    date_attr        : str | None  — attribute to read date from
    category_filter  : list[str]   — only keep items whose <category> matches one of these
    lang             : str | None  — language override
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from parsing.config import get_config
from parsing.parsers.base import BaseParser, ParsedItem
from shared.logging import get_logger

logger = get_logger(__name__)


def _strip_html(raw: str) -> str:
    soup = BeautifulSoup(raw, "lxml")
    return re.sub(r"\s+", " ", soup.get_text(separator=" ")).strip()


def _clean(tag) -> str:
    if tag is None:
        return ""
    return re.sub(r"\s+", " ", tag.get_text(separator=" ")).strip()


def _parse_rfc822(raw: str) -> datetime | None:
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
        return dt.astimezone(timezone.utc).replace(tzinfo=timezone.utc)
    except Exception:
        pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except Exception:
        return None


class RssParser(BaseParser):
    def __init__(self, source_id: int, source_config: dict[str, Any]) -> None:
        super().__init__(source_id, source_config)
        cfg = get_config()
        self._client = httpx.AsyncClient(
            timeout=cfg.scraper_timeout_sec,
            headers={"User-Agent": cfg.scraper_user_agent},
            follow_redirects=True,
        )

    @retry(
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def _get(self, url: str) -> httpx.Response:
        return await self._client.get(url)

    async def fetch(self) -> list[ParsedItem]:
        urls: list[str] = self.config.get("urls", [])
        follow_links: bool = self.config.get("follow_links", True)
        category_filter: list[str] = [
            c.lower() for c in self.config.get("category_filter", [])
        ]
        items: list[ParsedItem] = []

        for feed_url in urls:
            try:
                resp = await self._get(feed_url)
                soup = BeautifulSoup(resp.content, "lxml-xml")
            except Exception as exc:
                logger.warning("rss_feed_failed", url=feed_url, error=str(exc))
                continue

            entries = soup.find_all("item") or soup.find_all("entry")
            for entry in entries:
                item = self._parse_entry(entry, feed_url, category_filter)
                if item is None:
                    continue

                if follow_links and item.url:
                    full = await self._scrape_article(item.url, item)
                    if full:
                        item = full

                if item.text:
                    items.append(item)

        logger.info("rss_done", source_id=self.source_id, count=len(items))
        return items

    def _parse_entry(
        self,
        entry,
        feed_url: str,
        category_filter: list[str],
    ) -> ParsedItem | None:
        if category_filter:
            cats = [
                c.get_text().lower()
                for c in entry.find_all("category")
            ]
            if not any(
                any(f in cat for f in category_filter)
                for cat in cats
            ):
                return None

        title_tag = entry.find("title")
        title = _clean(title_tag) if title_tag else None

        link_tag = entry.find("link")
        if link_tag:
            url = link_tag.get("href") or _clean(link_tag) or None
        else:
            url = None
        if url and not url.startswith("http"):
            url = urljoin(feed_url, url)

        guid_tag = entry.find("guid")
        external_id = _clean(guid_tag) if guid_tag else url

        pub_tag = entry.find("pubDate") or entry.find("published") or entry.find("updated")
        published_at: datetime | None = None
        if pub_tag:
            published_at = _parse_rfc822(_clean(pub_tag))

        desc_tag = entry.find("description") or entry.find("summary") or entry.find("content")
        text = _strip_html(_clean(desc_tag)) if desc_tag else ""
        if not text and title:
            text = title

        return ParsedItem(
            url=url,
            title=title,
            text=text,
            published_at=published_at,
            external_id=external_id,
            lang=self.config.get("lang"),
            raw_payload={"feed_url": feed_url},
            raw_content=None,
            http_status=200,
        )

    async def _scrape_article(
        self,
        url: str,
        base_item: ParsedItem,
    ) -> ParsedItem | None:
        cfg = self.config
        try:
            resp = await self._get(url)
            soup = BeautifulSoup(resp.content, "lxml")
        except Exception as exc:
            logger.warning("rss_article_failed", url=url, error=str(exc))
            return base_item

        title = base_item.title
        if cfg.get("title_sel"):
            tag = soup.select_one(cfg["title_sel"])
            if tag:
                title = _clean(tag) or title

        text = base_item.text
        if cfg.get("text_sel"):
            tag = soup.select_one(cfg["text_sel"])
            if tag:
                fetched = _clean(tag)
                if fetched:
                    text = fetched

        published_at = base_item.published_at
        if cfg.get("date_sel"):
            date_el = soup.select_one(cfg["date_sel"])
            if date_el:
                raw = date_el.get(cfg.get("date_attr") or "datetime") or date_el.get_text()
                parsed = _parse_rfc822(str(raw))
                if parsed:
                    published_at = parsed

        return ParsedItem(
            url=url,
            title=title,
            text=text,
            author=base_item.author,
            published_at=published_at,
            external_id=base_item.external_id,
            lang=base_item.lang,
            raw_payload=base_item.raw_payload,
            raw_content=resp.content,
            http_status=resp.status_code,
        )

    async def close(self) -> None:
        await self._client.aclose()
