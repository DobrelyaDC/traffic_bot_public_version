from aiogram.utils.i18n import lazy_gettext as _


class ValidationMessage:
    something_went_wrong_oops = _(
        "Упс! Что то пошло не так, нажмите кнопку /start или попробуйте еще!"
    )
    invalid_token = _(
        "✘ Неверный формат.\n\n"
        "Попробуйте прислать токен еще раз или просто перешлите сообщение c токеном от @BotFather."
    )
