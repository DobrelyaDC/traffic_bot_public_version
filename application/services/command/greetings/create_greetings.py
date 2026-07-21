import typing

from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.greetings.get_greetings import GetAllGreetingsByBotIdQuery
from core_settings import settings
from domain.greetings.enums import GreetingEnums
from domain.greetings.models import CreateGreeting
from domain.greetings.repositories import GreetingRepository
from infrastructure.persistence.greetings import Greeting


class CreateGreetingService:
    def __init__(self):
        self.repository = GreetingRepository()

    async def handle(
        self, *,
        bot_id: str,
        name: typing.Optional[str] = None,
        text: typing.Optional[str] = None,
        html_text: typing.Optional[str] = None,
        md_text: typing.Optional[str] = None,
        media_url: typing.Optional[str] = None,
        file_id: typing.Optional[str] = None,
        format: typing.Optional[str] = None,
        options: typing.Optional[list[str]] = None,
        first_name: typing.Optional[str] = None,
        last_name: typing.Optional[str] = None,
        phone_number: typing.Optional[str] = None,
        vcard: typing.Optional[str] = None,
        buttons_url: typing.Optional[str] = None,
        preview: bool = True,
        parse_mode: typing.Optional[str] = None,
        greeting_type: GreetingEnums = GreetingEnums.after_request.value,
        delay: int = 0,
        cleaning: int = 0,
        repeat_joined: int = 1800,
        media_group_data: typing.Optional[list[dict]] = None,
        has_spoiler: bool = False,
        chain_id: typing.Optional[str] = None,
        session: AsyncSession,
        **kwargs
    ) -> bool | None | CreateGreeting:
        async with session.begin_nested():
            records = await GetAllGreetingsByBotIdQuery().get_current_bot_greetings(
                bot_id=bot_id,
                chain_id=chain_id,
                session=session,
                with_lock=True
            )
            records_count = len(records)
            if records_count >= settings.MAX_GREETINGS:
                return False

            records_by_type = [record for record in records if record.greeting_type == greeting_type]
            records_count = len(records_by_type)
            order_id = records_count + 1

            greeting: CreateGreeting = CreateGreeting.factory(
                id_=self.repository.generate_id(),
                name=name,
                text=text,
                html_text=html_text,
                md_text=md_text,
                media_url=media_url,
                file_id=file_id,
                format=format,
                options=options,
                first_name=first_name,
                last_name=last_name,
                phone_number=phone_number,
                vcard=vcard,
                buttons_url=buttons_url,
                preview=preview,
                parse_mode=parse_mode,
                greeting_type=greeting_type,
                delay=delay,
                cleaning=cleaning,
                repeat_joined=repeat_joined,
                bot_id=str(bot_id),
                media_group_data=media_group_data,
                has_spoiler=has_spoiler,
                chain_id=chain_id,
                order_id=order_id
            )
            is_created = await self.repository.create_with_order(
                table=Greeting(**greeting.to_orm()),
                session=session
            )
            if is_created is None:
                return None
        return greeting
