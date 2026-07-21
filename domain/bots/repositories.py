import typing
import uuid
from uuid import UUID

from domain.base.repositories import BaseRepository
from domain.bots import BotType
from domain.bots.models import BaseBotModel
from infrastructure.persistence import Base
from infrastructure.persistence.bots import Bot as BotTable
from infrastructure.persistence.bots import BotAdmins
from infrastructure.persistence.users import User
from sqlalchemy import delete, select, text
from sqlalchemy.orm import selectinload


class BotRepository(BaseRepository):
    user_id_key = 'user_id'

    async def get_by_user_id(
            self,
            session,
            *,
            table: Base,
            id_: typing.Union[uuid.UUID, str],
            user_id: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(
                    (
                        (table.user_id == str(user_id))
                        | (table.admins.any(User.user_id == str(user_id)))
                    )
                ).where(getattr(table, key) == str(id_))
            )
        )
        result = result.first()
        return result

    async def get_by_user_id_full_load(
            self,
            session,
            *,
            table: Base,
            id_: typing.Union[uuid.UUID, str],
            user_id: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(
                    (
                        (table.user_id == str(user_id))
                        | (table.admins.any(User.user_id == str(user_id)))
                    )
                ).where(getattr(table, key) == str(id_)).options(
                    selectinload(table.user), selectinload(table.admins)
                )
            )
        )
        result = result.first()
        return result

    async def get_all_by_key(
            self,
            session,
            *,
            table: typing.Type[BotTable],
            id_: typing.Union[uuid.UUID, str],
            user_table: typing.Type[User] = User,
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(
                    (
                        (getattr(table, key) == str(id_))
                        | (table.admins.any(User.user_id == str(id_)))
                        | (table.admins.any(table.id == str(id_)))
                    ),
                    (table.bot_type == BotType.TRAFFIC)
                ).order_by(table.created_at.asc())
            )
        )
        return result

    async def get_all(
            self,
            session,
            *,
            table: typing.Type[BotTable],

    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(select(table).where(table.bot_type == BotType.TRAFFIC).order_by(table.id.asc()))
        )
        return result

    async def get_by_token(
            self,
            *,
            table: typing.Type[BotTable],
            user_id: typing.Union[UUID, str],
            token: str,
            session
    ) -> BotTable:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(
                    (
                        (table.user_id == str(user_id))
                        | (table.admins.any(User.user_id == str(user_id)))
                    )
                ).where(table.token == str(token)).where(table.bot_type == BotType.TRAFFIC)
            )
        )
        result = result.first()
        return result

    async def get_by_token_any_type(
            self,
            *,
            table: typing.Type[BotTable],
            user_id: typing.Union[UUID, str],
            token: str,
            session
    ) -> BotTable:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(
                    (
                        (table.user_id == str(user_id))
                        | (table.admins.any(User.user_id == str(user_id)))
                    )
                ).where(table.token == str(token))
            )
        )
        result = result.first()
        return result

    async def get_by_key(
            self,
            session,
            *,
            table: Base,
            id_: typing.Union[uuid.UUID, str],
            key: str = 'id'
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(select(table).where(getattr(table, key) == str(id_))).where(
                table.bot_type == BotType.TRAFFIC
            )
        )
        result = result.one_or_none()
        return result

    async def create(self, model: BaseBotModel, session, table: Base = BotTable) -> BotTable:
        table = table(**model.to_orm())
        return await super().create(session=session, table=table)

    async def update(self, model: BaseBotModel, session, table: Base = BotTable) -> BotTable:
        table = table(**model.to_orm())
        return await super().update(session=session, table=table)

    async def transfer_bot(
        self,
        model: BaseBotModel,
        session,
        bot_table: Base = BotTable,
        admins_table: Base = BotAdmins
    ) -> BotTable:
        bot_table = bot_table(**model.to_orm())
        try:
            await session.merge(bot_table)
            await session.execute(delete(admins_table).where(admins_table.bot_id == bot_table.id))
            await session.commit()
        except Exception:
            await session.rollback()
        return bot_table

    async def delete_bot_admin(
        self,
        bot_id: str,
        user_id: str,
        session,
        admins_table: Base = BotAdmins
    ) -> bool:
        try:
            await session.execute(delete(admins_table).where(
                admins_table.user_id == user_id, admins_table.bot_id == bot_id)
            )
            await session.commit()
        except Exception:
            await session.rollback()
        return True

    async def get_all_ids_full_load(
            self,
            session,
            *,
            table: Base,
            ids_: list[typing.Union[uuid.UUID, str]]
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(table.id.in_(ids_)).where(table.bot_type == BotType.TRAFFIC).options(
                    selectinload(table.user), selectinload(table.admins)
                )
            )
        )
        result = result.all()
        return result

    async def get_all_full_load(
            self,
            session,
            *,
            table: typing.Type[BotTable],

    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(select(table).where(table.bot_type == BotType.TRAFFIC).options(
                selectinload(table.user), selectinload(table.admins)
            ))
        )
        return result

    async def get_all_by_ids(
            self,
            session,
            *,
            table: Base,
            ids_: list[typing.Union[uuid.UUID, str]]
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(table.id.in_(ids_)).where(table.bot_type == BotType.TRAFFIC)
            )
        )
        result = result.all()
        return result

    async def get_all_by_unique_ids(
            self,
            session,
            *,
            table: Base,
            ids_: list[typing.Union[uuid.UUID, str]]
    ) -> typing.Optional[Base]:
        result = await session.scalars(
            self.query_active_records(
                select(table).where(table.unique_bot_id.in_(ids_)).where(table.bot_type == BotType.TRAFFIC)
            )
        )
        result = result.all()
        return result

    async def mark_soft_deleted_posting_bot(
            self,
            session,
            *,
            id_: typing.Union[uuid.UUID, str]
    ) -> bool:
        try:
            async with session.begin_nested():
                all_task_ids = []
                result = await session.execute(text("""
                    UPDATE posts
                    SET status='FAILED', published_at=CURRENT_TIMESTAMP
                    WHERE channel_id IN (
                        SELECT id FROM channels WHERE bot_id = :bot_id
                    ) AND status='DRAFT' and publish_at is not null
                    RETURNING schedule_task_id, destroy_timer_task_id
                """), {'bot_id': str(id_)})
                for row in result:
                    all_task_ids.extend(row)

                if all_task_ids:
                    task_ids_str = ','.join(f"'{str(i)}'" for i in all_task_ids)
                    await session.execute(text(f"""
                        UPDATE tasks 
                        SET status='EXPIRED', date_done=CURRENT_TIMESTAMP 
                        WHERE id IN ({task_ids_str}) AND status='SCHEDULED'
                    """))
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return False
        return True

    async def mark_soft_deleted_store_bot(
            self,
            session,
            *,
            id_: typing.Union[uuid.UUID, str]
    ) -> bool:
        try:
            async with session.begin_nested():
                all_task_ids = []
                result = await session.execute(text("""
                    UPDATE mailings
                    SET status='FAILED', finished_at=CURRENT_TIMESTAMP
                    WHERE bot_id = :bot_id AND status='SCHEDULED'
                    RETURNING schedule_task_id
                """), {'bot_id': str(id_)})
                mailing_task_ids = [row[0] for row in result]
                all_task_ids.extend(mailing_task_ids)
                if all_task_ids:
                    task_ids_str = ','.join(f"'{str(i)}'" for i in all_task_ids)
                    await session.execute(text(f"""
                        UPDATE tasks
                        SET status='EXPIRED', date_done=CURRENT_TIMESTAMP
                        WHERE id IN ({task_ids_str}) AND status='SCHEDULED'
                    """))
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return False
        return True
