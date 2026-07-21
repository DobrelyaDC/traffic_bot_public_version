import datetime
import typing
import uuid
from operator import and_
from zoneinfo import ZoneInfo

from domain.base.repositories import BaseRepository
from domain.settings import BotSubscriptionTypes
from infrastructure.persistence import Base, BotSettings
from sqlalchemy import delete, func, select, update, or_, Integer


class BotSettingRepository(BaseRepository):

    async def get_all_by_ids(
            self,
            session,
            *,
            table: typing.Type[BotSettings],
            ids_: typing.List[typing.Union[uuid.UUID, str]],
            key: str = 'bot_id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(select(table).where(getattr(table, key).in_(ids_)))
        )
        return result

    async def delete(
            self,
            session,
            *,
            table: Base,
            setting_id: str,
            bot_id: str,
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == setting_id, table.bot_id == bot_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True

    async def collect_subscriptions(
            self,
            session,
            *,
            now: datetime.datetime,
            target_date: datetime.datetime,
    ):
        result = await session.scalars(
            self.query_active_records(
                select(BotSettings).filter(
                    BotSettings.subscribe_until >= now
                ).filter(
                    BotSettings.subscribe_until < target_date
                ).filter(BotSettings.subscription_type != BotSubscriptionTypes.FREE)
            )
        )
        return result.all()

    async def collect_cleaning_tasks_to_execute(
            self,
            session,
            now: datetime.datetime
    ):
        current_hour = now.hour
        current_minute = now.minute

        stmt = self.query_active_records(select(BotSettings).filter(
            (
                # for tasks that have never been run before and the current time has passed the scheduled time
                (
                    (BotSettings.last_cleaning_datetime.is_(None)) &
                    (BotSettings.regular_cleaning_hour.cast(Integer()) == current_hour) &
                    (BotSettings.regular_cleaning_minute.cast(Integer()) == current_minute)
                ) |
                (
                    (BotSettings.last_cleaning_datetime.is_(None)) &
                    (BotSettings.cleaning_first_run_datetime <= now)
                ) |
                # OR for tasks that are supposed to run every day and they last ran more than 24 hours ago
                (
                    (BotSettings.regular_cleaning_type == 'every_day') &
                    ((now - BotSettings.last_cleaning_datetime) >= datetime.timedelta(days=1))
                    # &
                    # (BotSettings.regular_cleaning_hour.cast(Integer()) == current_hour) &
                    # (BotSettings.regular_cleaning_minute.cast(Integer()) == current_minute)
                ) |
                (
                    (BotSettings.regular_cleaning_type == 'every_other_day') &
                    ((now - BotSettings.last_cleaning_datetime) >= datetime.timedelta(days=2))
                    # &
                    # (BotSettings.regular_cleaning_hour.cast(Integer()) == current_hour) &
                    # (BotSettings.regular_cleaning_minute.cast(Integer()) == current_minute)
                )
            )
        ).with_for_update())
        result = await session.execute(stmt)
        return result.scalars().all()
