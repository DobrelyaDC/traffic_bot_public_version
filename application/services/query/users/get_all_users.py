from domain.bots import BaseBot
from domain.bots.models import ChildBot
from domain.users import BaseUser
from domain.users.repositories import UserRepository
from infrastructure.persistence.users import User as UserTable
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseUserQuery


class GetAllUsersQuery(BaseUserQuery):
    def __init__(self):
        super().__init__()
        self.repository = UserRepository()

    async def handle(
            self,
            *,
            shared_session: AsyncSession,
    ) -> tuple[BaseUser, ...]:
        users = await self.repository.get_all(session=shared_session, table=UserTable) or []
        return tuple(BaseUser.model_validate(user) for user in users)