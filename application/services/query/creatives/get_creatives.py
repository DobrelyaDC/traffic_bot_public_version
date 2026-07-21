import typing
from uuid import UUID

from domain.creatives.models import BaseCreative
from domain.creatives.repositories import CreativeRepository
from infrastructure.persistence.creatives import Creative
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseCreativeQuery


class GetAllCreativesByBotIdQuery(BaseCreativeQuery):
    def __init__(self):
        super().__init__()
        self.repository = CreativeRepository()

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> tuple[BaseCreative, ...]:
        creatives = await self.repository.get_all_by_key(
            session=session,
            id_=bot_id,
            table=Creative,
            key=key
        ) or []
        return tuple(BaseCreative.model_validate(creative) for creative in creatives)

    async def get_creatives_count_by_ids(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> int:
        return await self.repository.get_count_by_list_key(
            session=session,
            ids_=bot_ids,
            table=Creative,
            key=key
        ) or 0


class GetCreativeByIdQuery(BaseCreativeQuery):
    def __init__(self):
        super().__init__()
        self.repository = CreativeRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[BaseCreative]:
        creative = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=Creative
        )
        if not creative:
            return None
        return BaseCreative.model_validate(creative)
