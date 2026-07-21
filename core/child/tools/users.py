import typing
import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from infrastructure.services.redis_cache import (
    RedisCacheKeys
)
from .base import ToDictMixin, get_redis_connection_storage


@dataclass
class UserSettings(ToDictMixin):
    def __init__(
        self,
        id: str = None,
        keyboard: typing.Optional[dict] = None,
        created_at: typing.Optional[datetime] = None,
        user_id: typing.Optional[str | uuid.UUID] = None,
        user_unique_id: typing.Optional[str] = None,
        deleted: typing.Optional[bool] = False,
        **kwargs
    ):
        self.id = str(id or uuid.uuid4())
        self.keyboard = keyboard
        self.created_at = created_at or datetime.now(ZoneInfo('UTC'))
        self.user_id = user_id
        self.user_unique_id = user_unique_id
        self.deleted = deleted


async def get_user_locale(user_id, is_async: bool = True):
    base_storage, redis_storage = get_redis_connection_storage(is_async=is_async)
    current_locale = await redis_storage.get(
        RedisCacheKeys.user_locale.format(user_id=str(user_id)),
    )
    current_locale = current_locale.get("locale", "uk")
    return current_locale


def build_admins_map(admins) -> str:
    def user_id_map(user_id):
        return f"""<a href="tg://user?id={user_id}">#ID{user_id}</a>"""
    return "\n".join(
        f'{user_id_map(admin.user_id if hasattr(admin, "user_id") else admin.id)}'
        f' <a href="tg://resolve?domain={admin.username}">'
        f"""{f'{admin.first_name or ""} {admin.last_name or ""}'.strip()}</a>"""
        for admin in admins
    )
