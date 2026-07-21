import datetime
import typing

from .models import BaseBotSettings


def get_bots_ids_from_admin_mailing(bots_settings: typing.Tuple[BaseBotSettings, ...]):
    return [
        str(bots_setting.bot_id) for bots_setting
        in bots_settings if (
            bots_setting.subscribe_until is None
            or bots_setting.subscribe_until <= datetime.datetime.now(datetime.UTC)
        )
    ]
