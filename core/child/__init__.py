from zoneinfo import ZoneInfo
import os

DISABLE_I18N = os.getenv('DISABLE_I18N', False)
if not DISABLE_I18N:
    from aiogram.utils.i18n import gettext, ngettext

from jinja2 import Environment, FileSystemLoader


def to_timezone(value, tz):
    return value.astimezone(ZoneInfo(tz))


jinja_env = Environment(
    extensions=['jinja2.ext.i18n'],
    loader=FileSystemLoader(searchpath="./core/child/templates")
)
jinja_env.filters['to_timezone'] = to_timezone
if not DISABLE_I18N:
    jinja_env.install_gettext_callables(gettext, ngettext, newstyle=True)
