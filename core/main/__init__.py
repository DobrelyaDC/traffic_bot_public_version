from aiogram.utils.i18n import gettext, ngettext
from jinja2 import Environment, FileSystemLoader

jinja_env = Environment(
    extensions=['jinja2.ext.i18n'],
    loader=FileSystemLoader(searchpath="./core/main/templates")
)
jinja_env.install_gettext_callables(gettext, ngettext, newstyle=True)
