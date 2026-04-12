from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ParsedItem:
    url: str | None
    title: str | None
    text: str
    author: str | None = None
    published_at: datetime | None = None
    lang: str | None = None
    external_id: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)
    raw_content: bytes | None = None
    http_status: int | None = None


class BaseParser(ABC):
    def __init__(self, source_id: int, source_config: dict[str, Any]) -> None:
        self.source_id = source_id
        self.config = source_config
        self.config_updates: dict[str, Any] = {}

    @abstractmethod
    async def fetch(self) -> list[ParsedItem]: ...

    async def close(self) -> None:
        pass
