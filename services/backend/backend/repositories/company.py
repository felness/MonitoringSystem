from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import Company, CompanyAlias, UserCompany


class CompanyRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_inn(self, inn: str) -> Company | None:
        result = await self.db.execute(select(Company).where(Company.inn == inn))
        return result.scalar_one_or_none()

    async def get_by_id(self, company_id: int) -> Company | None:
        result = await self.db.execute(select(Company).where(Company.id == company_id))
        return result.scalar_one_or_none()

    async def create(self, inn: str, name: str) -> Company:
        company = Company(inn=inn, name=name)
        self.db.add(company)
        await self.db.flush()
        await self.db.refresh(company)
        return company

    async def get_user_companies(self, user_id: int) -> list[Company]:
        result = await self.db.execute(
            select(Company)
            .join(UserCompany, UserCompany.company_id == Company.id)
            .where(UserCompany.user_id == user_id)
            .where(Company.is_active == True)
            .order_by(UserCompany.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_user_link(self, user_id: int, company_id: int) -> UserCompany | None:
        result = await self.db.execute(
            select(UserCompany)
            .where(UserCompany.user_id == user_id)
            .where(UserCompany.company_id == company_id)
        )
        return result.scalar_one_or_none()

    async def add_user_company(self, user_id: int, company_id: int) -> UserCompany:
        link = UserCompany(user_id=user_id, company_id=company_id)
        self.db.add(link)
        await self.db.flush()
        return link

    async def remove_user_company(self, user_id: int, company_id: int) -> bool:
        result = await self.db.execute(
            delete(UserCompany)
            .where(UserCompany.user_id == user_id)
            .where(UserCompany.company_id == company_id)
        )
        return result.rowcount > 0

    async def save_aliases(
        self,
        company_id: int,
        aliases: list[dict],
    ) -> None:
        """
        Upsert-ирует алиасы компании. aliases — список словарей:
        {"alias": str, "type": str, "weight": int}
        Конфликт по (company_id, alias) игнорируется.
        """
        if not aliases:
            return
        stmt = pg_insert(CompanyAlias).values(
            [{"company_id": company_id, **a} for a in aliases]
        )
        stmt = stmt.on_conflict_do_nothing(
            constraint="uq_company_alias_company_alias"
        )
        await self.db.execute(stmt)
