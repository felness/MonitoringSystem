from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import AppUser


class UserRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_email(self, email: str) -> AppUser | None:
        result = await self.db.execute(select(AppUser).where(AppUser.email == email))
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> AppUser | None:
        result = await self.db.execute(select(AppUser).where(AppUser.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_verification_token(self, token: str) -> AppUser | None:
        result = await self.db.execute(
            select(AppUser).where(AppUser.email_verification_token == token)
        )
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> AppUser:
        user = AppUser(**kwargs)
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def update_user(self, user_id: int, **kwargs) -> AppUser | None:
        await self.db.execute(
            update(AppUser).where(AppUser.id == user_id).values(**kwargs)
        )
        await self.db.flush()
        return await self.get_by_id(user_id)
