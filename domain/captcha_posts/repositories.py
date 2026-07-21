import json
import typing
import uuid

from sqlalchemy import delete, select, text

from domain.base.repositories import BaseRepository
from infrastructure.persistence import Base, CaptchaPost


class CaptchaPostRepository(BaseRepository):

    async def get_all_by_ids(
            self,
            session,
            *,
            table: typing.Type[CaptchaPost],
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

    async def update_buttons_stats(
            self,
            session,
            *,
            id_: typing.Union[uuid.UUID, str],
            table: Base,
            data: dict,
            key: str = 'bot_id'
    ) -> typing.Tuple[bool, typing.Optional[Base]]:
        try:
            table_name = table.__tablename__
            stmt = text(f"UPDATE {table_name} SET buttons_stats=:user_input WHERE {key} = :key_id")
            await session.execute(stmt, {'user_input': json.dumps(data), 'key_id': str(id_)})
            await session.commit()
        except Exception as e:
            await session.rollback()
            return False, None
        return True, table
