import typing
import uuid
from datetime import datetime
from uuid import UUID

from aiogram.types import User as AiogramUser
from pydantic import BaseModel, Field, field_validator

from domain.base.models import CreatedUpdatedAtModel, DeletedModel


class BaseUser(BaseModel):
    username: typing.Optional[str] = Field(unique=True)
    user_id: typing.Optional[str] = Field(unique=True)
    first_name: typing.Optional[str] = None
    last_name: typing.Optional[str] = None
    locale: typing.Optional[str] = ''
    email: typing.Optional[str] = ''
    balance: typing.Optional[float] = 0.0
    referral_user_id: typing.Optional[str] = None
    total_referral_users: typing.Optional[int] = 0
    referral_percent: typing.Optional[int] = 50
    total_collected_from_referrals: typing.Optional[float] = 0
    lottery_ticket: typing.Optional[str] = ''

    class Config:
        from_attributes = True

    def set_referral_user_id(self, target_id):
        self.referral_user_id = target_id

    @field_validator("user_id", "referral_user_id", mode='before')
    def transform_id_to_str(cls, value) -> str:
        return str(value) if value else None


class User(BaseUser):
    id: UUID
    admin: bool = False
    banned: bool = False

    @staticmethod
    def factory(id_: UUID | str, **data) -> 'User':
        return User(id=id_, **data)

    def to_orm(self) -> dict:
        self.id: str = str(self.id)
        return self.model_dump()

    class Config:
        from_attributes = True

    def is_exists(self):
        return bool(self.user_id)

    def __eq__(self, other):
        return self.user_id == getattr(other, "user_id", other)

    @property
    def user_full_name(self):
        return f"{self.first_name or ''} {self.last_name or ''}".strip()


class CreateUser(User):
    pass


def aiogram_user_to_pydantic(user: AiogramUser) -> BaseUser:
    return BaseUser(
        user_id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        username=user.username,
        locale=user.language_code
    )


class UserSettings(CreatedUpdatedAtModel, DeletedModel):
    id: str | uuid.UUID = ""
    keyboard: typing.Optional[dict] = None
    user_id: typing.Optional[str | uuid.UUID] = None
    user_unique_id: typing.Optional[str] = None

    class Config:
        from_attributes = True

    @staticmethod
    def factory(id_: UUID | str, **data) -> 'UserSettings':
        return UserSettings(id=id_, **data)


class CreateUserSettings(UserSettings):
    pass


class UpdateUserSettings(UserSettings):
    pass
