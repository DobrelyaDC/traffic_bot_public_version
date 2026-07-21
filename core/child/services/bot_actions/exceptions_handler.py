import asyncio
import functools
import gc
import traceback
from contextlib import suppress

from core.child.notifications import notify_from_main
from core.child.tools import build_sql_session, get_user_locale
from core.main.callback_buttons import close_button
from core.main.services import failed_task
from core.main.tools import BotActionTypeMapper
from core_settings import settings
from shared_globals import i18n


def exception_handler_decorator(source):
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(task_id, bot_id, **kwargs):
            try:
                result = await func(task_id=task_id, bot_id=bot_id, **kwargs)
                return result
            except Exception as e:
                print(
                    f"Exception occurred in the function: {func.__name__} {str(e)} "
                    f"for {task_id}, traceback: \n{traceback.format_exc()}"
                )
                with suppress(Exception):
                    chat_id = kwargs.get('chat_id', kwargs.get('user_id'))
                    for admin in settings.ADMINS:
                        user_locale = await get_user_locale(str(admin))
                        with i18n.context(), i18n.use_locale(user_locale):
                            if source == 'action':
                                if kwargs.get('action'):
                                    action = BotActionTypeMapper.actions_names[kwargs['action']].value
                                    extra_text = action
                            else:
                                action = BotActionTypeMapper.actions_names[source].value
                                extra_text = action
                            text = (
                                f"Упс, щось пішло не так з завданням\n"
                                f"ID завдання <code>{task_id}</code>\n"
                                f"ID бота <code>{bot_id}</code>\n"
                                f"ID користувача <code>{chat_id}</code>\n"
                                f"Операція <code>{extra_text}</code>"
                            )
                            await notify_from_main(
                                chat_id=admin,
                                message=text,
                                reply_markup=close_button()
                            )
                with suppress(Exception):
                    sessionmaker = build_sql_session()
                    async with sessionmaker() as session:
                        await failed_task(
                            task_id=task_id,
                            session=session,
                            exc_info=traceback.format_exc()
                        )
                    return False
        return wrapper
    return decorator
