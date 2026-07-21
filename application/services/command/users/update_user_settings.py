from sqlalchemy.ext.asyncio import AsyncSession

from domain.users.repositories import UserSettingsRepository
from infrastructure.persistence import UserSettings


class UpdateUserSettingsService:
    def __init__(self):
        self.repository = UserSettingsRepository()

    async def update_specific_fields(
            self,
            *,
            user_id: str,
            update_user_fields: dict,
            session: AsyncSession,
            key: str = 'user_unique_id'
    ):
        return await self.repository.update_specific_fields(
            key=key,
            id_=user_id,
            session=session,
            data=update_user_fields,
            table=UserSettings
        )
