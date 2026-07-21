import typing
from datetime import datetime
from uuid import uuid4

from domain.mailings import MailingStatusChoices
from domain.mailings.models import CreateMailing
from domain.mailings.repositories import MailingRepository
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.persistence.mailings import Mailing


class CreateMailingService:
    def __init__(self):
        self.repository = MailingRepository()

    async def handle(
            self, *,
            id: typing.Optional[str] = None,
            bot_id: typing.Optional[str] = None,
            text: typing.Optional[str] = None,
            html_text: typing.Optional[str] = None,
            md_text: typing.Optional[str] = None,
            media_url: typing.Optional[str] = None,
            file_id: typing.Optional[str] = None,
            options: typing.Optional[list[str]] = None,
            first_name: typing.Optional[str] = None,
            last_name: typing.Optional[str] = None,
            phone_number: typing.Optional[str] = None,
            vcard: typing.Optional[str] = None,
            buttons_url: typing.Optional[str] = None,
            preview: typing.Optional[bool] = None,
            parse_mode: typing.Optional[str] = None,
            cleaning: typing.Optional[int] = None,
            media_group_data: typing.Optional[list[dict]] = None,
            has_spoiler: typing.Optional[bool] = None,
            status: typing.Optional[MailingStatusChoices] = MailingStatusChoices.SCHEDULED,
            schedule_task_id: typing.Optional[str] = None,
            copy_mailing_bot_ids: typing.Optional[typing.List[str]] = None,
            scheduled_at: typing.Optional[datetime] = None,
            finished_at: typing.Optional[datetime] = None,
            format: typing.Optional[str] = None,
            session: AsyncSession,
            **kwargs
    ) -> CreateMailing | None:
        mailing: CreateMailing = CreateMailing.factory(
            id_=str(id or uuid4()),
            bot_id=bot_id,
            text=text,
            html_text=html_text,
            md_text=md_text,
            media_url=media_url,
            file_id=file_id,
            options=options,
            first_name=first_name,
            last_name=last_name,
            phone_number=phone_number,
            vcard=vcard,
            buttons_url=buttons_url,
            preview=preview,
            parse_mode=parse_mode,
            cleaning=cleaning,
            media_group_data=media_group_data,
            has_spoiler=has_spoiler,
            status=status,
            schedule_task_id=schedule_task_id,
            copy_mailing_bot_ids=copy_mailing_bot_ids,
            scheduled_at=scheduled_at,
            finished_at=finished_at,
            format=format
        )
        is_created = await self.repository.create(table=Mailing(**mailing.to_orm()), session=session)
        if is_created is None:
            return None
        return mailing
