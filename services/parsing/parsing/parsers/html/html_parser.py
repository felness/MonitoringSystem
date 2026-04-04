"""
HTML scraper parser — httpx + BeautifulSoup.

source.config keys:
    urls        : list[str]   — pages to scrape
    article_sel : str | None  — CSS selector for article container
    title_sel   : str | None  — CSS selector for title (fallback: h1)
    text_sel    : str | None  — CSS selector for body text
    author_sel  : str | None  — CSS selector for author
    date_sel    : str | None  — CSS selector for date element
    date_attr   : str | None  — attribute to read date from (e.g. "datetime")
    date_format : str | None  — strptime format
    item_sel    : str | None  — listing mode: iterate these elements
    link_sel    : str | None  — link selector inside item_sel element
    lang        : str | None  — language override
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from parsing.config import get_config
from parsing.parsers.base import BaseParser, ParsedItem
from shared.logging import get_logger

logger = get_logger(__name__)


def _clean(tag) -> str:
    if tag is None:
        return ""
    return re.sub(r"\s+", " ", tag.get_text(separator=" ")).strip()


def _parse_date(raw: str, fmt: str | None) -> datetime | None:
    raw = raw.strip()
    if fmt:
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


class HtmlParser(BaseParser):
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
        item_sel: str | None = self.config.get("item_sel")
        items: list[ParsedItem] = []

        for base_url in urls:
            try:
                resp = await self._get(base_url)
                soup = BeautifulSoup(resp.content, "lxml")
            except Exception as exc:
                logger.warning("html_page_failed", url=base_url, error=str(exc))
                continue

            if item_sel:
                for el in soup.select(item_sel):
                    if el.name == "a":
                        a = el
                    else:
                        a = el.select_one(self.config.get("link_sel") or "a")
                    if not a:
                        continue
                    href = str(a.get("href", ""))
                    if not href.startswith("http"):
                        href = urljoin(base_url, href)
                    parsed = await self._scrape_article(href)
                    if parsed:
                        items.append(parsed)
            else:
                parsed = await self._scrape_article(
                    base_url,
                    prefetched_soup=soup,
                    prefetched_bytes=resp.content,
                    http_status=resp.status_code,
                )
                if parsed:
                    items.append(parsed)

        logger.info("html_done", source_id=self.source_id, count=len(items))
        return items

    async def _scrape_article(
        self,
        url: str,
        *,
        prefetched_soup: BeautifulSoup | None = None,
        prefetched_bytes: bytes | None = None,
        http_status: int | None = None,
    ) -> ParsedItem | None:
        cfg = self.config

        if prefetched_soup is None:
            try:
                resp = await self._get(url)
                soup = BeautifulSoup(resp.content, "lxml")
                raw_bytes = resp.content
                http_status = resp.status_code
            except Exception as exc:
                logger.warning("html_article_failed", url=url, error=str(exc))
                return None
        else:
            soup = prefetched_soup
            raw_bytes = prefetched_bytes or b""

        root = soup.select_one(cfg["article_sel"]) if cfg.get("article_sel") else soup
        title = _clean(root.select_one(cfg.get("title_sel") or "h1")) or None
        text_tag = root.select_one(cfg["text_sel"]) if cfg.get("text_sel") else root
        text = _clean(text_tag)
        if not text:
            return None

        author = None
        if cfg.get("author_sel"):
            author = _clean(root.select_one(cfg["author_sel"])) or None

        published_at: datetime | None = None
        if cfg.get("date_sel"):
            date_el = root.select_one(cfg["date_sel"])
            if date_el:
                raw = date_el.get(cfg.get("date_attr") or "datetime") or date_el.get_text()
                published_at = _parse_date(str(raw), cfg.get("date_format"))

        return ParsedItem(
            url=url,
            title=title,
            text=text,
            author=author,
            published_at=published_at,
            lang=cfg.get("lang"),
            raw_payload={"url": url, "http_status": http_status},
            raw_content=raw_bytes,
            http_status=http_status,
        )

    async def close(self) -> None:
        await self._client.aclose()
