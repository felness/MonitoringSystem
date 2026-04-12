from typing import Any

from parsing.parsers.base import BaseParser
from parsing.parsers.html.html_parser import HtmlParser
from parsing.parsers.rss.rss_parser import RssParser
from parsing.parsers.telegram.telegram_parser import TelegramParser

_REGISTRY: dict[str, type[BaseParser]] = {
    "html": HtmlParser,
    "rss": RssParser,
    "telegram": TelegramParser,
}

SUPPORTED_TYPES = frozenset(_REGISTRY)


def get_parser(source_type: str, source_id: int, config: dict[str, Any]) -> BaseParser:
    cls = _REGISTRY.get(source_type)
    if cls is None:
        raise ValueError(
            f"No parser for source type '{source_type}'. "
            f"Supported: {sorted(SUPPORTED_TYPES)}"
        )
    return cls(source_id, config)
