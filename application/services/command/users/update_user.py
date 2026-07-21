from domain.users.repositories import UserRepository
from sqlalchemy.ext.asyncio import AsyncSession


class UpdateUserService:
    def __init__(self):
        self.repository = UserRepository()

    async def increment_referral_users(
        self,
        *,
        user_id: str,
        session: AsyncSession
    ):
        return await self.repository.increment_referral_users(user_id=user_id, session=session)

    async def increment_balance(
        self,
        *,
        user_id: str,
        balance: float,
        session: AsyncSession
    ):
        if balance > 0:
            return await self.repository.increment_balance(user_id=user_id, session=session, balance=balance)

    async def unincrement_balance(
        self,
        *,
        user_id: str,
        balance: float,
        session: AsyncSession
    ):
        if balance > 0:
            user = await self.repository.get_by_id_or_username(user_id=user_id, session=session)
            if user.balance - balance >= 0:
                return await self.repository.unincrement_balance(user_id=user_id, session=session, balance=balance)
            return False
        return False

    async def update_specific_fields(
        self,
        *,
        user_id: str,
        update_user_fields: dict,
        session: AsyncSession
    ):
        return await self.repository.update_specific_fields(
            user_id_=user_id,
            session=session,
            data=update_user_fields
        )
