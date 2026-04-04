"""
Поиск компаний по именам, извлечённым NER-моделью.

Логика матчинга (по убыванию приоритета):
  1. Точное совпадение с company.name_norm или company_alias.alias_norm
  2. Точное совпадение с func.lower(company.name) или func.lower(alias.alias)
"""
from __future__ import annotations

import re

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import Company, CompanyAlias


def normalize(text: str) -> str:
    """Нормализация: нижний регистр, удаление лишних пробелов и пунктуации."""
    text = text.lower().strip()
    text = re.sub(r"[«»""''\"']", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


class CompanyRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def find_by_names(self, names: list[str]) -> dict[str, int]:
        """
        Принимает список строк (результат NER).
        Возвращает словарь {normalize(name): company_id} для найденных совпадений.
        """
        if not names:
            return {}

        normalized = [normalize(n) for n in names]
        result: dict[str, int] = {}

        # Поиск по company.name / company.name_norm
        company_rows = await self._db.execute(
            select(Company.id, Company.name, Company.name_norm)
            .where(Company.is_active.is_(True))
            .where(
                or_(
                    Company.name_norm.in_(normalized),
                    func.lower(Company.name).in_(normalized),
                )
            )
        )
        for row in company_rows.all():
            key = row.name_norm or normalize(row.name)
            result[key] = row.id

        # Поиск по company_alias.alias / company_alias.alias_norm
        alias_rows = await self._db.execute(
            select(CompanyAlias.company_id, CompanyAlias.alias, CompanyAlias.alias_norm)
            .where(
                or_(
                    CompanyAlias.alias_norm.in_(normalized),
                    func.lower(CompanyAlias.alias).in_(normalized),
                )
            )
        )
        for row in alias_rows.all():
            key = row.alias_norm or normalize(row.alias)
            result[key] = row.company_id

        return result
