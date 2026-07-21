import typing
from uuid import UUID

from domain.users.models import User
from infrastructure.persistence import Base
from infrastructure.persistence.users import User as UserTable
from sqlalchemy import or_, select, update, delete
from sqlalchemy.sql.functions import coalesce

from ..base.repositories import BaseRepository


class UserRepository(BaseRepository):
    user_id_key = 'user_id'
    skip_filter_deleted = True

    async def increment_referral_users(self, user_id: typing.Union[UUID, str], session, increment_value: int = 1):
        try:
            await session.execute(update(UserTable).where(UserTable.user_id == user_id).values(
                total_referral_users=coalesce(UserTable.total_referral_users, 0) + increment_value
            ))
            await session.commit()
        except Exception as e:
            print(e)
            await session.rollback()
            return False
        return True

    async def increment_balance(self, user_id: typing.Union[UUID, str], session, balance: float):
        try:
            await session.execute(update(UserTable).where(UserTable.user_id == user_id).values(
                balance=coalesce(UserTable.balance, 0.0) + balance,
                total_collected_from_referrals=coalesce(UserTable.total_collected_from_referrals, 0.0) + balance
            ))
            await session.commit()
        except Exception as e:
            print(f"Failed increment {balance} for {user_id}")
            await session.rollback()
            return False
        return True

    async def unincrement_balance(self, user_id: typing.Union[UUID, str], session, balance: float):
        try:
            await session.execute(update(UserTable).where(UserTable.user_id == user_id).values(
                balance=coalesce(UserTable.balance, 0.0) - balance
            ))
            await session.commit()
            await session.commit()
        except Exception as e:
            print(f"Failed unincrement {balance} for {user_id}. Exception: {e}")
            await session.rollback()
            return False
        return True

    async def get_by_id(
        self, user_id: typing.Union[UUID, str], session, key: str = 'id'
    ) -> UserTable:
        return await self.get_by_key(session=session, table=UserTable, id_=user_id, key=key)

    async def get_by_id_or_username(
        self, user_id: typing.Union[UUID, str], session
    ) -> UserTable:
        result = await session.scalars(
            select(UserTable).where(
                or_(UserTable.user_id == user_id, UserTable.username == user_id)
            )
        )
        result = result.one_or_none()
        return result

    async def get_by_ids_or_usernames(
        self, user_ids: list[typing.Union[UUID, str]], session
    ) -> list[UserTable]:
        result = await session.scalars(
            select(UserTable).where(
                or_(UserTable.user_id.in_(user_ids), UserTable.username.in_(user_ids))
            )
        )
        result = result.all()
        return result

    async def create(self, user: User, session) -> UserTable:
        user = UserTable(**user.to_orm())
        return await super().create(session=session, table=user)

    async def update_specific_fields(
        self,
        session,
        *,
        user_id_: int | str,
        data: dict
    ) -> bool:
        try:
            await session.execute(
                update(UserTable).where(UserTable.user_id == str(user_id_)).values(**data)
            )
            await session.commit()
        except Exception:
            await session.rollback()
            return False
        return True


class UserSettingsRepository(BaseRepository):
    async def update_specific_fields(
            self,
            session,
            *,
            id_: typing.Union[UUID, str],
            table: Base,
            data: dict,
            key: str = 'user_id'
    ) -> typing.Tuple[bool, typing.Optional[Base]]:
        return await super().update_specific_fields(
            session=session,
            id_=id_,
            table=table,
            data=data,
            key=key
        )

    async def delete(
        self,
        session,
        *,
        table: Base,
        settings_id: str,
        user_id: str,
    ) -> bool:
        try:
            await session.execute(self.query_active_records(delete(table).where(
                table.id == settings_id, table.user_id == user_id)
            ))
            await session.commit()
        except Exception:
            await session.rollback()
        return True
