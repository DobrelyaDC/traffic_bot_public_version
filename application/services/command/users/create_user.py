import typing

from aiogram.types import User as AiogramUser

from application.services.command.users.update_user import UpdateUserService
from application.services.query.users.get_user import GetUserByIdQuery
from domain.users.models import CreateUser, aiogram_user_to_pydantic
from domain.users.repositories import UserRepository
from sqlalchemy.ext.asyncio import AsyncSession


class CreateUserService:
    def __init__(self):
        self.repository = UserRepository()

    async def handle(
        self,
        *,
        user_data: AiogramUser,
        session: AsyncSession,
        referral_id: typing.Optional[str | int] = None
    ):
        user = aiogram_user_to_pydantic(user=user_data)
        if referral_id:
            user.set_referral_user_id(referral_id)

        exists_user = await GetUserByIdQuery().handle(
            user_id=user.user_id,
            session=session,
            key=UserRepository.user_id_key
        )
        if exists_user:
            update_service = UpdateUserService()
            await update_service.update_specific_fields(
                user_id=user.user_id,
                session=session,
                update_user_fields={
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name
                }
            )
            return exists_user, True
        user = CreateUser.factory(
            id_=self.repository.generate_id(),
            **user.model_dump()
        )
        created = await self.repository.create(user=user, session=session)
        created = user if created else None
        return created, False
