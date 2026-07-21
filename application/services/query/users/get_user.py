import typing
from uuid import UUID

from domain.users.models import User
from domain.users.repositories import UserRepository
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseUserQuery


class GetUserByIdQuery(BaseUserQuery):
    def __init__(self):
        super().__init__()
        self.repository = UserRepository()

    async def handle(
            self,
            *,
            user_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'id'
    ) -> typing.Optional[User]:
        user = await self.repository.get_by_id(user_id=user_id, session=session, key=key)
        if not user:
            return None

        return User.model_validate(user)


class GetUserByUserIdQuery(BaseUserQuery):
    def __init__(self):
        super().__init__()
        self.repository = UserRepository()

    async def handle(
            self,
            *,
            user_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'user_id'
    ) -> typing.Optional[User]:
        user = await self.repository.get_by_id(user_id=user_id, session=session, key=key)
        if not user:
            return None

        return User.model_validate(user)

    async def handle_for_id_or_username(
            self,
            *,
            user_id: str,
            session: AsyncSession,
    ) -> typing.Optional[User]:
        user = await self.repository.get_by_id_or_username(user_id=user_id, session=session)
        if not user:
            return None

        return User.model_validate(user)

    async def handle_for_ids_or_usernames(
            self,
            *,
            user_ids: list[str],
            session: AsyncSession,
    ) -> typing.Optional[list[User]]:
        users = await self.repository.get_by_ids_or_usernames(user_ids=user_ids, session=session)
        if not users:
            return []
        return [User.model_validate(user) for user in users]
