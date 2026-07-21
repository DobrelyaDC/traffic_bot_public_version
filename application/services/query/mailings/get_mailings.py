import datetime
import typing
from uuid import UUID

from domain.mailings.models import BaseMailing
from domain.mailings.repositories import MailingRepository
from infrastructure.persistence.mailings import Mailing
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.base import BaseMailingQuery


class GetAllMailingByBotIdQuery(BaseMailingQuery):
    def __init__(self):
        super().__init__()
        self.repository = MailingRepository()

    async def handle(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> tuple[BaseMailing, ...]:
        mailings = await self.repository.get_all_by_key(
            session=session,
            id_=bot_id,
            table=Mailing,
            key=key
        ) or []
        return tuple(BaseMailing.model_validate(mailing) for mailing in mailings)

    async def get_all_mailings_by_date_and_ids(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            session: AsyncSession,
            limit: typing.Optional[int] = None
    ) -> tuple[BaseMailing, ...]:
        mailings = await self.repository.get_all_by_date(
            session=session,
            bot_ids=bot_ids,
            start_date=start_date,
            end_date=end_date,
            table=Mailing,
            limit=limit
        ) or []
        return tuple(BaseMailing.model_validate(mailing) for mailing in mailings)

    async def get_scheduled_mailings_by_date_and_ids(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            start_date: datetime.datetime,
            end_date: datetime.datetime,
            session: AsyncSession,
            limit: typing.Optional[int] = None
    ) -> tuple[BaseMailing, ...]:
        mailings = await self.repository.get_scheduled_by_date(
            session=session,
            bot_ids=bot_ids,
            start_date=start_date,
            end_date=end_date,
            table=Mailing,
            limit=limit
        ) or []
        return tuple(BaseMailing.model_validate(mailing) for mailing in mailings)

    async def get_mailings_count_by_ids(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'bot_id'
    ) -> int:
        return await self.repository.get_count_by_list_key(
            session=session,
            ids_=bot_ids,
            table=Mailing,
            key=key
        ) or 0

    async def get_latest_success_mailing(
            self,
            *,
            bot_ids: typing.List[typing.Union[str, UUID]],
            session: AsyncSession,
            key: str = 'bot_id'
    ):
        return await self.repository.get_latest_success(
            session=session,
            ids_=bot_ids,
            table=Mailing,
            key=key
        )

    async def get_all_scheduled(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            session: AsyncSession
    ) -> tuple[BaseMailing, ...]:
        mailings = await self.repository.get_all_scheduled(
            session=session,
            bot_id=bot_id,
            table=Mailing
        ) or []
        return tuple(BaseMailing.model_validate(mailing) for mailing in mailings)

    async def get_all_scheduled_specific_fields(
            self,
            *,
            bot_id: typing.Union[str, UUID],
            fields: list,
            session: AsyncSession
    ) -> list[typing.Any]:
        data = await self.repository.get_all_scheduled_specific_fields(
            session=session,
            bot_id=bot_id,
            table=Mailing,
            specific_fields=fields
        ) or []
        return list(data)


class GetMailingByIdQuery(BaseMailingQuery):
    def __init__(self):
        super().__init__()
        self.repository = MailingRepository()

    async def handle(
            self,
            *,
            id_: typing.Union[str, UUID],
            session: AsyncSession
    ) -> typing.Optional[BaseMailing]:
        mailing = await self.repository.get_by_key(
            session=session,
            id_=id_,
            table=Mailing
        )
        if not mailing:
            return None
        return BaseMailing.model_validate(mailing)
