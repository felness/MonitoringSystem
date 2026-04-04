"""
Клиент DaData для поиска компании по ИНН.
Документация: https://dadata.ru/api/find-party/
"""
from __future__ import annotations

from dataclasses import dataclass

import httpx

_DADATA_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party"
_TIMEOUT = 5.0


@dataclass
class CompanyInfo:
    """Данные о компании из DaData."""
    inn: str
    ogrn: str | None
    kpp: str | None
    full_name: str | None       # ПУБЛИЧНОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО "СБЕРБАНК РОССИИ"
    short_name: str | None      # ПАО Сбербанк
    full_name_no_opf: str | None   # СБЕРБАНК РОССИЙ
    short_name_no_opf: str | None  # Сбербанк


async def lookup_by_inn(inn: str, api_key: str) -> CompanyInfo | None:
    """
    Ищет компанию по ИНН в DaData.
    Возвращает None если ключ не задан, ИНН не найден или произошла ошибка.
    """
    if not api_key:
        return None

    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.post(
                _DADATA_URL,
                headers=headers,
                json={"query": inn, "count": 1},
            )
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return None

    suggestions = data.get("suggestions") or []
    if not suggestions:
        return None

    party = suggestions[0].get("data", {})
    name_block = party.get("name", {})

    return CompanyInfo(
        inn=party.get("inn", inn),
        ogrn=party.get("ogrn"),
        kpp=party.get("kpp"),
        full_name=name_block.get("full_with_opf"),
        short_name=name_block.get("short_with_opf"),
        full_name_no_opf=name_block.get("full"),
        short_name_no_opf=name_block.get("short"),
    )


def extract_aliases(info: CompanyInfo) -> list[dict[str, str]]:
    """
    Возвращает список алиасов для записи в company_alias.
    Каждый элемент: {alias, type, weight}
    """
    candidates = [
        (info.short_name, "short_with_opf", 10),        # ПАО Сбербанк
        (info.short_name_no_opf, "short", 9),           # Сбербанк
        (info.full_name, "full_with_opf", 5),           # ПАО СБЕРБАНК РОССИЙ
        (info.full_name_no_opf, "full", 4),             # СБЕРБАНК РОССИЙ
    ]
    seen: set[str] = set()
    result = []
    for alias, alias_type, weight in candidates:
        if alias and alias not in seen:
            seen.add(alias)
            result.append({"alias": alias, "type": alias_type, "weight": weight})
    return result
