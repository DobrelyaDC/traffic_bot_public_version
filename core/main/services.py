import datetime
import typing
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.bots.update_bot_settings import UpdateSettingService
from application.services.command.bulk_requests.update_bulk_requests import UpdateBulkRequestService
from application.services.command.cleaning.create_cleaning import CreateCleaningService
from application.services.command.cleaning.update_cleaning import UpdateCleaningService
from application.services.command.mailing.create_mailing import CreateMailingService
from application.services.command.mailing.update_mailing import UpdateMailingPostService
from application.services.command.tasks.create_task import CreateTaskService
from application.services.command.tasks.update_task import UpdateTaskService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery
from application.services.query.tasks.get_tasks import GetTaskService
from core.child.tools import BotSettings, update_bot_settings_in_cache, get_bot_subscription_status, \
    build_sql_all_sessions
from core.main.tools import MailingPost, Cleaning, BulkRequest
from domain.bulk_requests import BulkRequestStatusChoices, RequestsHandleTypeChoices
from domain.cleaning import CleaningStatusChoices, CleaningEnums
from domain.mailings import MailingStatusChoices
from domain.tasks import TaskBase
from domain.users_state.enums import UsersStateActions, UsersStateCollection
from domain.users_state.repositories import UsersStateRepository
from infrastructure.persistence import ChannelSettings
from infrastructure.persistence.bulk_requests import BulkRequest as BulkRequestModel
from infrastructure.persistence.cleaning import Cleaning as CleaningModel
from infrastructure.persistence.tasks import Task as TaskModel


async def process_update_bot_global_actions_settings(
    task_id,
    bot_task_action_type: typing.Optional[UsersStateActions],
    bot_unique_bot_id,
    session,
    shared_session,
    redis_storage
):
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bot_settings = BotSettings(**bot_settings.model_dump())
    new_data = bot_settings.set_bot_task_action(
        task_id=task_id,
        bot_task_action_type=bot_task_action_type
    )
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_settings.bot_id),
        data=new_data,
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )


async def update_bot_global_actions_settings(
    task_id,
    bot_task_action_type: typing.Optional[UsersStateActions],
    bot_unique_bot_id,
    session,
    shared_session,
    redis_storage
):
    if session is None and shared_session is None:
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            await process_update_bot_global_actions_settings(
                task_id,
                bot_task_action_type,
                bot_unique_bot_id,
                session,
                shared_session,
                redis_storage
            )
    else:
        await process_update_bot_global_actions_settings(
            task_id,
            bot_task_action_type,
            bot_unique_bot_id,
            session,
            shared_session,
            redis_storage
        )


async def update_task(task_id: str, session: AsyncSession, command: str = 'set_progress'):
    task_model = await GetTaskService().get_by_id(session=session, id_=task_id)
    if task_model:
        update_task_service = UpdateTaskService()
        task_base = TaskBase.model_validate(task_model.__dict__)
        getattr(task_base, command)()
        await update_task_service.handle(
            model=task_base,
            target_model=task_model,
            session=session
        )


async def failed_task(task_id: str, session: AsyncSession, exc_info: str):
    task_model = await GetTaskService().get_by_id(session=session, id_=task_id)
    if task_model:
        update_task_service = UpdateTaskService()
        task_base = TaskBase.model_validate(task_model.__dict__)
        task_base.set_failed(exc_info)
        await update_task_service.handle(
            model=task_base,
            target_model=task_model,
            session=session
        )


async def update_mailing_state(
    mailing_id: str,
    status: MailingStatusChoices,
    session: AsyncSession,
    finished_at: typing.Optional[datetime.datetime] = None
):
    service = UpdateMailingPostService()
    await service.update_specific_fields(
        id_=str(mailing_id),
        data={
            "status": status,
            "finished_at": finished_at
        },
        session=session
    )


async def update_cleaning_state(
    cleaning_id: str,
    status: CleaningStatusChoices,
    session: AsyncSession,
    finished_at: typing.Optional[datetime.datetime] = None
):
    service = UpdateCleaningService()
    await service.update_specific_fields(
        id_=str(cleaning_id),
        data={
            "status": status,
            "finished_at": finished_at
        },
        session=session
    )


async def update_bulk_request_state(
    bulk_request_id: str,
    status: BulkRequestStatusChoices,
    session: AsyncSession,
    total_accepted: int = 0,
    finished_at: typing.Optional[datetime.datetime] = None
):
    service = UpdateBulkRequestService()
    await service.update_specific_fields(
        id_=str(bulk_request_id),
        data={
            "status": status,
            "finished_at": finished_at,
            "total_accepted": total_accepted
        },
        session=session
    )


async def create_mailing_copies(
    mailing_post: MailingPost,
    session: AsyncSession,
    shared_session: AsyncSession,
    user_id
):
    from core.child.tasks import process_tasks

    if mailing_post.copy_mailing_bot_ids:
        bots = await GetAllBotsByUserIdQuery().get_all_by_ids(
            ids_=mailing_post.copy_mailing_bot_ids,
            session=shared_session
        )
        bots_map = {str(bot.id): bot for bot in bots}
        bot_settings = await GetBotSettingsByIdQuery(None).get_all_by_ids(
            ids_=list(bots_map.keys()),
            session=session
        )
        bot_settings_bank = {str(bot_setting.bot_id): bot_setting for bot_setting in bot_settings}
        for copy_bot_id in mailing_post.copy_mailing_bot_ids:
            copy_to_bot = bots_map.get(copy_bot_id)
            bot_settings = bot_settings_bank.get(copy_bot_id)
            if copy_to_bot and bot_settings:
                sub_allowance = get_bot_subscription_status(bot_settings)
                if sub_allowance.copy_mailing is False:
                    continue

                copy_post = mailing_post.create_copy()
                mailing_service = CreateMailingService()
                is_created = await mailing_service.handle(
                    **copy_post.to_dict(),
                    bot_id=str(copy_bot_id),
                    session=session
                )
                if is_created:
                    task = await CreateTaskService().handle(
                        id_=str(copy_post.schedule_task_id),
                        task_type='global_bot_task_action',
                        eta=copy_post.scheduled_at,
                        expire=copy_post.scheduled_at + datetime.timedelta(days=5),
                        submitted_kwargs={
                            "mailing_id": str(copy_post.id),
                            "task_id": str(copy_post.schedule_task_id),
                            "bot_token": copy_to_bot.token,
                            "bot_id": str(copy_to_bot.unique_bot_id),
                            "user_id": user_id,
                            "action": UsersStateActions.MAILING.value,
                            "bot_name": copy_to_bot.name
                        },
                        session=session
                    )
                    if task:
                        await process_tasks(
                            str(copy_post.schedule_task_id),
                            str(copy_post.schedule_task_id),
                            session
                        )


async def create_cleaning_copies(
    cleaning: Cleaning,
    session: AsyncSession,
    shared_session: AsyncSession,
    user_id
):
    from core.child.tasks import process_tasks

    if cleaning.copy_cleaning_bot_ids:
        bots = await GetAllBotsByUserIdQuery().get_all_by_ids(
            ids_=cleaning.copy_cleaning_bot_ids,
            session=shared_session
        )
        bots_map = {str(bot.id): bot for bot in bots}
        for copy_bot_id in cleaning.copy_cleaning_bot_ids:
            copy_to_bot = bots_map.get(copy_bot_id)
            if copy_to_bot:
                copy_cleaning = cleaning.create_copy(bot_id=copy_bot_id)
                cleaning_service = CreateCleaningService()
                is_created = await cleaning_service.handle(
                    **copy_cleaning.to_dict(),
                    session=session
                )
                if is_created:
                    task = await CreateTaskService().handle(
                        id_=str(copy_cleaning.schedule_task_id),
                        task_type='global_bot_task_action',
                        eta=copy_cleaning.scheduled_at,
                        expire=copy_cleaning.scheduled_at + datetime.timedelta(days=5),
                        submitted_kwargs={
                            "cleaning_id": str(copy_cleaning.id),
                            "task_id": str(copy_cleaning.schedule_task_id),
                            "bot_token": copy_to_bot.token,
                            "bot_id": str(copy_to_bot.unique_bot_id),
                            "user_id": user_id,
                            "action": UsersStateActions.CLEANING.value,
                            "bot_name": copy_to_bot.name
                        },
                        session=session
                    )
                    if task:
                        await process_tasks(
                            str(copy_cleaning.schedule_task_id),
                            str(copy_cleaning.schedule_task_id),
                            session
                        )


async def create_regular_cleaning_tasks(
    now: datetime,
    bots_map: dict,
    bot_id: str,
    cleaning_type: CleaningEnums,
    session: AsyncSession,
):
    cleaning = Cleaning(
        id=str(uuid.uuid4()),
        bot_id=str(bot_id),
        schedule_task_id=str(uuid.uuid4()),
        scheduled_at=now,
        status=CleaningStatusChoices.SCHEDULED,
        cleaning_type=cleaning_type,
        is_regular=True
    )
    cleaning.generate_schedule_task_id()

    bot = bots_map.get(bot_id)
    if bot:
        session.add(
            CleaningModel(**cleaning.to_dict())
        )
        task_model = TaskBase.factory(id_=cleaning.schedule_task_id)
        task_model.set_scheduled(
            id_=cleaning.schedule_task_id,
            task_type='global_bot_task_action',
            eta=cleaning.scheduled_at,
            expire=cleaning.scheduled_at + datetime.timedelta(days=5),
            submitted_kwargs={
                "cleaning_id": str(cleaning.id),
                "task_id": str(cleaning.schedule_task_id),
                "bot_token": bot.token,
                "bot_id": str(bot.unique_bot_id),
                "user_id": bot.user_id,
                "admins_ids": [admin.user_id for admin in bot.admins],
                "action": UsersStateActions.CLEANING.value,
                "bot_name": bot.name
            },
        )
        session.add(
            TaskModel(
                **task_model.to_orm(),
            )
        )


async def create_regular_channel_bulk_request_tasks(
    now: datetime,
    bots_map: dict,
    channel_settings: ChannelSettings,
    session: AsyncSession,
):
    bulk_request = BulkRequest(
        channel_id=str(channel_settings.channel_id),
        tg_channel_id=str(channel_settings.channel.channel_id),
        limit_subscription_approve=channel_settings.limit_subscription_approve,
        id=str(uuid.uuid4()),
        schedule_task_id=str(uuid.uuid4()),
        scheduled_at=now,
        is_regular=True
    )
    bot = bots_map.get(str(channel_settings.channel.bot_id))
    if bot:
        session.add(
            BulkRequestModel(**bulk_request.to_dict())
        )
        task_model = TaskBase.factory(id_=bulk_request.schedule_task_id)
        task_model.set_scheduled(
            id_=str(bulk_request.schedule_task_id),
            task_type='global_bot_task_action',
            eta=bulk_request.scheduled_at,
            expire=bulk_request.scheduled_at + datetime.timedelta(days=5),
            submitted_kwargs={
                "bulk_request_id": str(bulk_request.id),
                "task_id": str(bulk_request.schedule_task_id),
                "chat_id": bulk_request.tg_channel_id,
                "bot_token": bot.token,
                "bot_id": str(bot.unique_bot_id),
                "user_id": bot.user_id,
                "admins_ids": [admin.user_id for admin in bot.admins],
                "bulk_request_type": RequestsHandleTypeChoices.APPROVE_ALL.value,
                "action": UsersStateActions.BULK_ACCEPT.value,
                "bot_name": bot.name,
                "channel_name": str(channel_settings.channel.title)
            }
        )
        session.add(
            TaskModel(
                **task_model.to_orm(),
            )
        )

async def get_bot_captcha_stats(mongo_session, unique_bot_id, bot_timezone) -> list:
    user_stats_repo = UsersStateRepository(client=mongo_session.client, session=mongo_session)
    db = user_stats_repo.get_db()
    collection = await user_stats_repo.get_collection(
        db=db,
        collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
    )
    pipeline = user_stats_repo.captcha_stats(bot_id=str(unique_bot_id), bot_timezone=bot_timezone)
    results = await collection.aggregate(pipeline).to_list(length=None)
    return next(iter(results), {}).get('stats', [])
