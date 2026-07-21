import typing
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseUserSettingsQuery
from domain.users import UserSettings as BaseUserSettings
from infrastructure.persistence import UserSettings


class GetUserSettingsByIdQuery(BaseUserSettingsQuery):

    async def handle(
            self,
            *,
            user_id: typing.Union[str, uuid.UUID] = None,
            session: AsyncSession,
            key: str = 'user_id'
    ) -> typing.Optional[BaseUserSettings]:
        user_settings = await self.repository.get_by_key(
            session=session,
            id_=str(user_id),
            table=UserSettings,
            key=key
        )
        if not user_settings:
            return None
        return BaseUserSettings.model_validate(user_settings)
