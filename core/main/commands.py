from aiogram.types import BotCommand
from aiogram.utils.i18n import lazy_gettext as _

bot_commands = (
    ("/start", "перезапустити / restart"),
    ("/help", "меню підтримки / support menu"),
    ("/prime", "підписка та ціни / tariffs and prices"),
    ("/ref", "реферальна панель / referral panel"),
    ("/add", "добавити бота / add bot"),
    ("/lang", "вибрати мову / choose language / выбрать язык"),
    ("/content", "контент-план"),
    ("/mailing", "розсилка"),
    ("/greeting", "привітання"),
    ("/clean", "чистка"),
    ("/captcha", "капча"),
    ("/channels", "канали"),
    ("/purchase", "закуп"),
    ("/creatives", "креативи"),
    ("/settings", "налаштування"),
    ("/mybots", "мої боти")
)


def get_pull_bot_commands(i18n, target=None):
    bot_pull_commands = []
    with i18n.context(), i18n.use_locale(target or i18n.default_locale):
        for cmd in bot_commands:
            bot_pull_commands.append(BotCommand(command=cmd[0], description=cmd[1]))

    return bot_pull_commands
