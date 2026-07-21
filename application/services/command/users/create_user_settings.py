import uuid

from application.services.query.users.get_user_settings import GetUserSettingsByIdQuery
from core.child.tools.users import UserSettings as ChildUserSettings
from domain.users import CreateUserSettings
from domain.users.repositories import UserSettingsRepository
from infrastructure.persistence import UserSettings
from sqlalchemy.ext.asyncio import AsyncSession


class CreateUserSettingsService:
    def __init__(self):
        self.repository = UserSettingsRepository()

    async def handle(
            self, *,
            session: AsyncSession,
            user_id: str,
            user_unique_id: str,
            **kwargs
    ) -> CreateUserSettings | None:
        exists_user_settings = await GetUserSettingsByIdQuery().handle(
            user_id=user_id,
            session=session
        )
        if exists_user_settings:
            return CreateUserSettings(**exists_user_settings.model_dump())

        user_settings = ChildUserSettings(
            id=str(uuid.uuid4()),
            user_id=user_id,
            user_unique_id=user_unique_id,
            **kwargs
        )
        model = CreateUserSettings(**user_settings.to_dict())
        is_created = await self.repository.create(table=UserSettings(**model.model_dump()), session=session)
        if is_created is None:
            return None
        return model
