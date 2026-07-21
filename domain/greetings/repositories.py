import typing
import uuid

from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from domain.base.repositories import BaseRepository
from infrastructure.persistence import Base
from infrastructure.persistence.greetings import Greeting


class GreetingRepository(BaseRepository):
    async def get_count_by_list_key(
            self,
            session,
            *,
            table: Base,
            ids_: typing.List[typing.Union[uuid.UUID, str]],
            key: str = 'id'
    ) -> int:
        result = await session.execute(
            select(func.count()).where(and_(getattr(table, key).in_(ids_), table.deleted == False))
        )
        return result.scalar()

    async def get_current_bot_greetings_all_chains(
            self,
            session,
            *,
            bot_id: typing.Union[uuid.UUID, str],
            with_lock: bool = True
    ) -> int:
        q = self.query_active_records(select(Greeting).where(
            and_(
                Greeting.bot_id == bot_id,
            )
        ).options(
           selectinload(Greeting.chain)
        ))
        if with_lock:
            q = q.with_for_update()

        result = await session.execute(q)
        return result.scalars().all()

    async def get_current_bot_greetings(
            self,
            session,
            *,
            bot_id: typing.Union[uuid.UUID, str],
            chain_id: typing.Optional[str] = None,
            with_lock: bool = True
    ) -> int:
        q = self.query_active_records(select(Greeting).where(
            and_(
                Greeting.bot_id == bot_id,
                Greeting.chain_id == chain_id
            )
        ))
        if with_lock:
            q = q.with_for_update()

        result = await session.execute(q)
        return result.scalars().all()

    async def get_current_bot_greetings_by_type(
            self,
            session,
            *,
            bot_id: typing.Union[uuid.UUID, str],
            greeting_type: str,
            chain_id: typing.Optional[str] = None,
            with_lock: bool = False
    ) -> int:
        q = self.query_active_records(select(Greeting).where(
            and_(
                Greeting.bot_id == bot_id,
                Greeting.greeting_type == greeting_type,
                Greeting.chain_id == chain_id
            )
        ).order_by(Greeting.order_id))
        if with_lock:
            q = q.with_for_update()
        result = await session.execute(q)
        return result.scalars().all()

    async def delete(
        self,
        session,
        *,
        table: Base,
        greeting_id: str,
        bot_id: str,
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == greeting_id, table.bot_id == bot_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True

    async def shift_order_id_up(self, session, order_id, bot_id, chain_id, greeting_type):
        await session.execute(
            update(Greeting).where(
                and_(
                    Greeting.bot_id == bot_id,
                    Greeting.order_id >= order_id,
                    Greeting.chain_id == chain_id,
                    Greeting.deleted == False,
                    Greeting.greeting_type == greeting_type
                )
            ).values(order_id=Greeting.order_id + 1)
        )

    async def shift_order_id_down(self, session, order_id, bot_id, chain_id, greeting_type):
        await session.execute(
            update(Greeting).where(
                and_(
                    Greeting.bot_id == bot_id,
                    Greeting.order_id > order_id,
                    Greeting.chain_id == chain_id,
                    Greeting.deleted == False,
                    Greeting.greeting_type == greeting_type
                )
            ).values(order_id=Greeting.order_id - 1)
        )

    async def create_with_order(self, table: Greeting, session: AsyncSession):
        try:
            await self.shift_order_id_up(session, table.order_id, table.bot_id, table.chain_id, table.greeting_type)
            session.add(table)
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return None
        return table

    async def delete_with_order(self, greeting_id, bot_id, chain_id, order_id, greeting_type, session: AsyncSession):
        try:
            await self.shift_order_id_down(session, order_id, str(bot_id), chain_id, greeting_type)
            await session.execute(self.query_active_records(delete(Greeting).where(
                Greeting.id == str(greeting_id), Greeting.bot_id == str(bot_id))
            ))
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return False
        return True

    async def bulk_update_orders(self, records, items, session: AsyncSession):
        try:
            records_map = {str(record.id): record for record in records}
            for item in items:
                record = records_map.get(str(item.id))
                if record:
                    record.order_id = item.order_id
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return False
        return True


class GreetingChainRepository(BaseRepository):

    async def delete(
        self,
        session,
        *,
        table: Base,
        greeting_chain_id: str,
        bot_id: str,
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == greeting_chain_id, table.bot_id == bot_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True
