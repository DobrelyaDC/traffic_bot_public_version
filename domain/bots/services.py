import datetime
import typing

from .models import ChildBot


def collect_child_bot_names(bots: typing.List[ChildBot]) -> set:
    return {bot.name for bot in bots}
