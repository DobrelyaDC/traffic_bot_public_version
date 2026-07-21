import asyncio
import random
import string
from datetime import datetime

from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramUnauthorizedError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, PreCheckoutQuery
from motor.motor_asyncio import AsyncIOMotorClientSession
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.bots.create_bot import CreateBotService
from application.services.command.bots.update_bot import UpdateBotService
from application.services.command.users.create_user import CreateUserService
from application.services.command.users.create_user_settings import CreateUserSettingsService
from application.services.command.users.update_user import UpdateUserService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetBotByTokenQuery, GetAllBotsByUserIdQuery, \
    GetBotByIdAndUserIdQuery
from application.services.query.captcha_posts.get_captcha_post import GetCaptchaPostByIdQuery
from application.services.query.cleaning.get_cleaning import GetAllCleaningByBotIdQuery
from application.services.query.creatives.get_creatives import GetAllCreativesByBotIdQuery
from application.services.query.greetings.get_greetings import GetAllGreetingsByBotIdQuery
from application.services.query.mailings.get_mailings import GetAllMailingByBotIdQuery
from application.services.query.orders.get_order import GetOrderByIdQuery
from application.services.query.users.get_all_users import GetAllUsersQuery
from application.services.query.users.get_user import GetUserByUserIdQuery
from application.services.query.users.get_user_settings import GetUserSettingsByIdQuery
from application.services.query.users.user_state import collect_bot_stats_with_cache
from core_settings import settings
from domain.bots import BotType, BaseBot, ChildBot
from domain.settings import BotSubscriptionTypes
from domain.settings.services import get_bots_ids_from_admin_mailing
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys
from .buttons import (
    ButtonStart, ButtonAddBot, ButtonMyBots, ButtonGreetings, ButtonMailing, ButtonCreatives, ButtonCleaning,
    ButtonCaptcha, ButtonChannels, ButtonSettings, ButtonPurchase, ButtonMainMenu, ButtonLanguage, ButtonContentPlan,
    ButtonHelp, ButtonPartners, ButtonWin
)
from .callback_buttons import start_window_markup, my_bots_panel_markup, add_bot_markup, back_to_markup, \
    AutoAcceptableCD, BotAction, main_menu_markup, BotCD, choice_bot_for_event_markup, change_language_markup, \
    LanguageCD, partners_markup, MyBotsPageCD
from .filters import check_bots
from .forms import Form
from .handlers_captcha import router as set_router_captcha, message_main_captcha_window, callback_main_captcha_window
from .handlers_channels import router as set_router_channels, message_main_channels_window, \
    callback_main_channels_window
from .handlers_cleaning import router as set_router_cleaning, message_main_cleaning_window, \
    callback_main_cleaning_window
from .handlers_content_plan import callback_main_content_plan_window, message_main_content_plan_window
from .handlers_content_plan import router as set_router_content_plan
from .handlers_creative import router as set_router_creative, message_main_creative_window, \
    callback_main_creative_window
from .handlers_greeting import router as set_router_greeting, callback_main_greeting_window, \
    message_main_greeting_window
from .handlers_mailing import router as set_router_mailing, message_main_mailing_window, callback_main_mailing_window
from .handlers_purchase import router as set_router_purchase, message_main_purchase_window, \
    callback_main_purchase_window
from .handlers_settings import router as set_router_settings, message_main_settings_window, \
    callback_main_settings_window, callback_subscription_selection
from .message_bank import BaseMessages
from .tools import FormEnums, KeyboardEnums, NotificationEnums, DefaultKeyboard, \
    BotActionTypeMapper, convert_progress_to_smile
from .utils import parser_bot_token_from_text, send_news_to_users, send_admin_message_to_users
from .validators import is_bot_token
from ..child.tools import get_user_locale, build_bot_settings_represent_date, get_bot_subscription_status
from ..child.validators import ValidationMessage
from ..logger_utils import build_logger
from ..utils import partners_pre_build

router = Router(name="main")
router.include_router(set_router_captcha)
router.include_router(set_router_channels)
router.include_router(set_router_cleaning)
router.include_router(set_router_creative)
router.include_router(set_router_greeting)
router.include_router(set_router_mailing)
router.include_router(set_router_purchase)
router.include_router(set_router_settings)
router.include_router(set_router_content_plan)

logger = build_logger(__name__)

background_tasks = set()


@router.message(Command(commands=["start"]))
async def command_start_handler(message: Message, command, session: AsyncSession, shared_session: AsyncSession, state: FSMContext):
    await state.clear()
    referral_id = command.args
    parent_user = None
    if referral_id:
        parent_user = await GetUserByUserIdQuery().handle(
            user_id=referral_id,
            session=shared_session
        )
    user, is_exists = await CreateUserService().handle(
        user_data=message.from_user,
        session=shared_session,
        referral_id=referral_id if parent_user else None
    )
    if referral_id and not is_exists and parent_user:
        await UpdateUserService().increment_referral_users(user_id=str(parent_user.user_id), session=shared_session)

    user_settings = await CreateUserSettingsService().handle(
        session=session,
        user_id=str(user.id),
        user_unique_id=str(user.user_id),
        keyboard=DefaultKeyboard().keyboard_dict
    )
    await message.answer(
        ButtonStart.reply_text.render(
            site_link='https://example.com'
        ),
        reply_markup=start_window_markup(keyboard_dict=user_settings.keyboard),
        disable_web_page_preview=True
    )


@router.callback_query(F.data == "my_bots")
@router.callback_query(MyBotsPageCD.filter(F.action == BotAction.MY_BOTS_PAGE))
async def callback_menu_my_bots(call: CallbackQuery, shared_session: AsyncSession, callback_data: MyBotsPageCD = None):
    bots = await GetAllBotsByUserIdQuery().handle(user_id=call.from_user.id, session=shared_session)

    if bots and len(bots) > 0:
        current_page = callback_data.current_page if callback_data else 0
        target_action = callback_data.target_action if callback_data else -1
        total_items = len(bots)
        start_index = current_page * settings.PAGINATION_ITEMS_PER_PAGE
        end_index = min((current_page + 1) * settings.PAGINATION_ITEMS_PER_PAGE, total_items)
        page_bots = bots[start_index:end_index]

        if target_action == -1:
            await call.message.edit_text(
                text=BaseMessages.my_bots.format(count_bots=total_items),
                reply_markup=my_bots_panel_markup(
                    bots=page_bots,
                    current_page=current_page,
                    total_items=total_items,
                    start_index=start_index,
                    end_index=end_index
                )
            )
        else:
            action = BotAction(target_action)
            back_callback = None
            if action == BotAction.CONTENT_PLAN_SET_BOT:
                back_callback = "content_plan_mailing_view_menu"
            await call.message.edit_text(
                text=BaseMessages.choice_bots.value,
                reply_markup=choice_bot_for_event_markup(
                    bots=page_bots,
                    action=action,
                    current_page=current_page,
                    total_items=total_items,
                    start_index=start_index,
                    end_index=end_index,
                    back_callback=back_callback
                )
            )
    else:
        await call.message.answer(
            text=BaseMessages.offer_add_new_bot.value,
            reply_markup=add_bot_markup()
        )


@router.message(Command(commands=["lang"]))
async def command_lang_handler(message: Message):
    user_locale = await get_user_locale(str(message.from_user.id))
    await message.answer(
        ButtonLanguage.text.value,
        reply_markup=change_language_markup(user_locale, cls_callback=LanguageCD, action=BotAction.CHANGE_LANGUAGE)
    )


@router.callback_query(LanguageCD.filter(F.action == BotAction.CHANGE_LANGUAGE))
async def command_bot_lang_handler(call: CallbackQuery, callback_data: LanguageCD, state: FSMContext, session: AsyncSession,
                                   shared_session: AsyncSession, bot: Bot, redis_storage: RedisCacheRepository):
    from shared_globals import i18n
    user = await GetUserByUserIdQuery().handle(
        user_id=str(call.from_user.id),
        session=shared_session
    )
    if user:
        await redis_storage.set(
            RedisCacheKeys.user_locale.format(user_id=str(user.user_id)),
            {"locale": callback_data.target},
            expiration=None
        )
        user_settings = await GetUserSettingsByIdQuery().handle(
            user_id=call.from_user.id,
            session=session,
            key='user_unique_id'
        )
        with i18n.context(), i18n.use_locale(callback_data.target):
            await call.answer(
                ButtonLanguage.after_change_text.value,
                show_alert=True
            )
            await call.message.delete()
            await call.message.answer(
                ButtonStart.reply_text.render(),
                reply_markup=start_window_markup(keyboard_dict=user_settings.keyboard)
            )


@router.message(Command(commands=["help"]))
async def command_help_handler(message: Message):
    await message.reply(
        text=ButtonHelp.reply_text.render()
    )


@router.message(Command(commands=["win"]))
async def command_win_handler(message: Message, shared_session: AsyncSession):
    user = await GetUserByUserIdQuery().handle(
        user_id=str(message.from_user.id),
        session=shared_session
    )
    if user:
        lottery_ticket = user.lottery_ticket
        if not user.lottery_ticket:
            lottery_ticket = (''.join(random.choice(string.ascii_letters + string.digits) for _ in range(4))).upper()
            await UpdateUserService().update_specific_fields(
                user_id=str(user.user_id),
                update_user_fields={'lottery_ticket': lottery_ticket},
                session=shared_session
            )
        await message.reply(
            text=ButtonWin.reply_text.render(
                ticket=lottery_ticket
            ),
            disable_web_page_preview=True
        )


@router.message(Command(commands=["add"]))
async def command_add_new_bot_handler(message: Message, state: FSMContext, shared_session: AsyncSession):
    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)
    markup = back_to_markup("my_bots") if len(bots) > 0 else None

    await state.set_state(Form.add_new_bot)
    await message.answer(
        text=ButtonAddBot.reply_text.render(),
        reply_markup=markup
    )


@router.message(Command(commands=["prime"]), check_bots)
async def command_prime_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)

    if len(bots) == 1:
        current_bot = bots[0]
        if current_bot.user_id != message.from_user.id:
            owner = await GetUserByUserIdQuery().handle(user_id=current_bot.user_id, session=shared_session)
            owner_name = owner.username if owner.username else owner.first_name
        else:
            owner_name = message.from_user.username if message.from_user.username else message.from_user.first_name

        await state.update_data(
            {
                FormEnums.bot_uuid: str(current_bot.id),
                FormEnums.bot_index: str(0),
                FormEnums.bot_name: current_bot.name,
                FormEnums.bot_token: current_bot.token,
                FormEnums.bot_unique_bot_id: current_bot.unique_bot_id,
                FormEnums.created_at: str(current_bot.created_at),
                FormEnums.owner_id: str(current_bot.user_id),
                FormEnums.owner_name: str(owner_name)
            }
        )

        await callback_subscription_selection(
            call=message,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )
    else:
        total_items = len(bots)
        end_index = min(settings.PAGINATION_ITEMS_PER_PAGE, total_items)
        await message.answer(
            text=BaseMessages.choice_bots.value,
            reply_markup=choice_bot_for_event_markup(
                bots=bots[:end_index],
                action=BotAction.SELECT_BOT_FOR_PRIME,
                current_page=0,
                total_items=total_items,
                start_index=0,
                end_index=end_index
            )
        )


@router.message(Command(commands=["ref"]))
async def command_partners_handler(message: Message, shared_session: AsyncSession, state: FSMContext):
    await state.clear()
    (
        balance,
        total_referral_users,
        total_collected_from_referrals,
        referral_percent,
        ref_link,
        main_bot_username
    ) = await partners_pre_build(message=message, session=shared_session)

    await message.reply(
        text=ButtonPartners.reply_text.render(
            balance=balance,
            total_referral_users=total_referral_users,
            total_collected_from_referrals=total_collected_from_referrals,
            ref_link=ref_link,
            referral_percent=referral_percent
        ),
        reply_markup=partners_markup(ref_link),
        disable_web_page_preview=True
    )


@router.message(Command(commands=["mybots"]), check_bots)
@router.message(F.text == ButtonMyBots.text, check_bots)
async def menu_my_bots(message: Message, shared_session: AsyncSession, bots: BaseBot | tuple[ChildBot, ...] = None):
    if bots is None:
        bots = await GetAllBotsByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)

    total_items = len(bots)
    start_index = 0
    end_index = min(settings.PAGINATION_ITEMS_PER_PAGE, total_items)
    page_bots = bots[start_index:end_index]

    await message.answer(
        text=BaseMessages.my_bots.format(count_bots=total_items),
        reply_markup=my_bots_panel_markup(
            bots=page_bots,
            current_page=0,
            total_items=total_items,
            start_index=start_index,
            end_index=end_index
        )
    )


@router.message(Command(commands=["greeting"]), check_bots)
@router.message(F.text == ButtonGreetings.text, check_bots)
async def command_greeting_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.greeting
    )


@router.message(Command(commands=["mailing"]), check_bots)
@router.message(F.text == ButtonMailing.text, check_bots)
async def command_mailing_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.mailing
    )


@router.message(Command(commands=["creatives"]), check_bots)
@router.message(F.text == ButtonCreatives.text, check_bots)
async def command_creatives_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.creatives
    )


@router.message(Command(commands=["clean"]), check_bots)
@router.message(F.text == ButtonCleaning.text, check_bots)
async def command_clean_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.cleaning
    )


@router.message(Command(commands=["captcha"]), check_bots)
@router.message(F.text == ButtonCaptcha.text, check_bots)
async def command_captcha_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.captcha
    )


@router.message(Command(commands=["channels"]), check_bots)
@router.message(F.text == ButtonChannels.text, check_bots)
async def command_channels_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.channels
    )


@router.message(Command(commands=["purchase"]), check_bots)
@router.message(F.text == ButtonPurchase.text, check_bots)
async def command_purchase_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.purchase
    )


@router.message(Command(commands=["content"]), check_bots)
@router.message(F.text == ButtonContentPlan.text, check_bots)
async def command_content_plan_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.content_plan
    )


@router.message(Command(commands=["settings"]), check_bots)
@router.message(F.text == ButtonSettings.text, check_bots)
async def command_settings_handler(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    await command_choice_bots(
        message=message,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session,
        keyboard_enums=KeyboardEnums.settings
    )


@router.message(Command(commands=["admin_news"]))
async def command_admin_news_handler(
        message: Message,
        bot: Bot,
        shared_session: AsyncSession
):
    user = await GetUserByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)
    if not user.admin:
        return

    data = message.html_text.split(' %%%\n')
    news = data[1]

    users = await GetAllUsersQuery().handle(shared_session=shared_session)

    task = asyncio.create_task(send_news_to_users(users=users, text=news, bot=bot))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


@router.message(Command(commands=["admin_message"]))
async def command_admin_message_handler(
        message: Message,
        bot: Bot,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession
):
    user = await GetUserByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)
    if not user.admin:
        return

    data = message.text.split(' - ')
    try:
        dt = datetime.strptime(data[1], "%d/%m/%Y %H:%M")
    except:
        return

    bots_settings = await GetBotSettingsByIdQuery(redis_storage).get_all(
        session=session
    )
    bots_ids = get_bots_ids_from_admin_mailing(bots_settings)
    bots = await GetAllBotsByUserIdQuery().get_all_by_ids(session=shared_session, ids_=bots_ids)

    task = asyncio.create_task(send_admin_message_to_users(db_bots=bots, time=dt, bot=bot))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


@router.callback_query(F.data == "add_new_bot")
async def callback_add_new_bot(call: CallbackQuery, shared_session: AsyncSession, state: FSMContext):
    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)
    markup = back_to_markup("my_bots") if len(bots) > 0 else None

    await state.set_state(Form.add_new_bot)
    await call.message.edit_text(
        text=ButtonAddBot.reply_text.render(),
        reply_markup=markup
    )


async def command_choice_bots(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession,
        keyboard_enums: KeyboardEnums
):
    await state.update_data(new_event=keyboard_enums)
    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)

    if len(bots) == 1:
        bot = bots[0]
        if bot.user_id != message.from_user.id:
            owner = await GetUserByUserIdQuery().handle(user_id=bot.user_id, session=shared_session)
            owner_name = owner.username if owner.username else owner.first_name
        else:
            owner_name = message.from_user.username if message.from_user.username else message.from_user.first_name

        await state.update_data(
            {
                FormEnums.bot_uuid: str(bot.id),
                FormEnums.bot_index: str(0),
                FormEnums.bot_name: bot.name,
                FormEnums.bot_token: bot.token,
                FormEnums.bot_unique_bot_id: bot.unique_bot_id,
                FormEnums.created_at: str(bot.created_at),
                FormEnums.owner_id: str(bot.user_id),
                FormEnums.owner_name: str(owner_name)
            }
        )

        await wrapper_message_new_event(
            message=message,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session,
            keyboard_enums=keyboard_enums
        )
    else:
        total_items = len(bots)
        end_index = min(settings.PAGINATION_ITEMS_PER_PAGE, total_items)
        await message.answer(
            text=BaseMessages.choice_bots.value,
            reply_markup=choice_bot_for_event_markup(
                bots=bots[:end_index],
                action=BotAction.NEW_EVENT,
                current_page=0,
                total_items=total_items,
                start_index=0,
                end_index=end_index
            )
        )


@router.callback_query(BotCD.filter(F.action == BotAction.SWITCH_BOT))
async def command_bot_switch_handler(call: CallbackQuery, callback_data: BotCD, state: FSMContext,
                                     shared_session: AsyncSession,
                                     session: AsyncSession,
                                     mongo_session: AsyncIOMotorClientSession,
                                     redis_storage: RedisCacheRepository):
    data = await state.get_data()
    bot_index = data.get(FormEnums.bot_index)
    bot_index = int(bot_index)
    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)
    new_index = bot_index + callback_data.index
    if new_index < 0:
        new_index = len(bots) - 1
    elif new_index >= len(bots):
        new_index = 0

    new_bot = bots[new_index]

    if new_bot.user_id != call.from_user.id:
        owner = await GetUserByUserIdQuery().handle(user_id=new_bot.user_id, session=shared_session)
        owner_name = owner.username if owner.username else owner.first_name
    else:
        owner_name = call.from_user.username if call.from_user.username else call.from_user.first_name

    await state.update_data(
        {
            FormEnums.bot_uuid: str(new_bot.id),
            FormEnums.bot_index: str(new_index),
            FormEnums.bot_name: new_bot.name,
            FormEnums.bot_token: new_bot.token,
            FormEnums.bot_unique_bot_id: new_bot.unique_bot_id,
            FormEnums.created_at: str(new_bot.created_at),
            FormEnums.owner_id: str(new_bot.user_id),
            FormEnums.owner_name: str(owner_name)
        }
    )
    await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(new_bot.unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(new_bot.id),
        session=session,
        shared_session=shared_session
    )
    await callback_main_menu(
        call=call,
        session=session,
        shared_session=shared_session,
        state=state,
        mongo_session=mongo_session,
        redis_storage=redis_storage)


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_BOT))
async def command_bot_select_handler(call: CallbackQuery, callback_data: AutoAcceptableCD, state: FSMContext,
                                     session: AsyncSession,
                                     shared_session: AsyncSession,
                                     mongo_session: AsyncIOMotorClientSession,
                                     redis_storage: RedisCacheRepository, bot: Bot):
    bot_from_db = await GetBotByIdAndUserIdQuery().handle(
        bot_id=str(callback_data.uuid),
        user_id=str(call.from_user.id),
        session=shared_session
    )
    if not bot_from_db:
        return

    if bot_from_db.user_id != call.from_user.id:
        owner = await GetUserByUserIdQuery().handle(user_id=bot_from_db.user_id, session=shared_session)
        owner_name = owner.username if owner.username else owner.first_name
    else:
        owner_name = call.from_user.username if call.from_user.username else call.from_user.first_name

    await state.update_data(
        {
            FormEnums.bot_uuid: str(bot_from_db.id),
            FormEnums.bot_index: str(callback_data.index),
            FormEnums.bot_name: bot_from_db.name,
            FormEnums.bot_token: bot_from_db.token,
            FormEnums.bot_unique_bot_id: bot_from_db.unique_bot_id,
            FormEnums.created_at: str(bot_from_db.created_at),
            FormEnums.owner_id: str(bot_from_db.user_id),
            FormEnums.owner_name: str(owner_name)
        }
    )

    await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_from_db.unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(bot_from_db.unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    await callback_main_menu(
        call=call,
        session=session,
        shared_session=shared_session,
        state=state,
        mongo_session=mongo_session,
        redis_storage=redis_storage
    )


async def _clear_bot_settings(with_clear, unique_bot_id, redis_storage):
    settings_lock_key = RedisCacheKeys.bot_settings_lock.format(
        bot_id=unique_bot_id
    )
    if with_clear:
        settings_lock_key_exists = await redis_storage.simple_get(settings_lock_key)
        if not settings_lock_key_exists:
            await redis_storage.simple_set(settings_lock_key, 1, expiration=10)
            await redis_storage.delete(RedisCacheKeys.bot_settings.format(
                bot_id=str(unique_bot_id)
            ))


@router.callback_query(F.data == "main_menu")
async def callback_main_menu(
        call: CallbackQuery,
        shared_session: AsyncSession,
        session: AsyncSession,
        state: FSMContext,
        mongo_session: AsyncIOMotorClientSession,
        redis_storage: RedisCacheRepository,
        with_clear: bool = False
):
    data = await state.get_data()
    bot_name = data.get(FormEnums.bot_name)
    unique_bot_id = data.get(FormEnums.bot_unique_bot_id)
    bot_id = data.get(FormEnums.bot_uuid)
    owner_id = data.get(FormEnums.owner_id)
    owner_name = data.get(FormEnums.owner_name)

    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(call.from_user.id), session=shared_session)

    await _clear_bot_settings(with_clear, unique_bot_id, redis_storage)

    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(unique_bot_id),
        session=session,
        shared_session=shared_session
    )
    bot_stats = await collect_bot_stats_with_cache(
        unique_bot_id=str(unique_bot_id),
        mongo_session=mongo_session,
        redis_storage=redis_storage,
        tz=bot_settings.timezone,
        with_clear=with_clear
    )
    user_locale = await get_user_locale(user_id=call.from_user.id)
    greetings_count = await GetAllGreetingsByBotIdQuery().get_greetings_count_by_ids(
        bot_ids=[str(bot_id)],
        session=session
    )
    mailing_selector = GetAllMailingByBotIdQuery()
    latest_mailing = await mailing_selector.get_latest_success_mailing(
        bot_ids=[str(bot_id)],
        session=session
    )
    creatives_selector = GetAllCreativesByBotIdQuery()
    creatives_count = await creatives_selector.get_creatives_count_by_ids(
        bot_ids=[str(bot_id)],
        session=session
    )
    last_mailing_date = '➖'
    if latest_mailing:
        last_mailing_date, _ = await build_bot_settings_represent_date(
            latest_mailing.finished_at,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )

    latest_cleaning = await GetAllCleaningByBotIdQuery().get_latest_success_cleaning(
        bot_ids=[str(bot_id)],
        session=session
    )
    last_cleaning_date = '➖'
    if latest_cleaning:
        last_cleaning_date, _ = await build_bot_settings_represent_date(
            latest_cleaning.finished_at,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )

    sub_allowance = get_bot_subscription_status(bot_settings)
    subscription_name = BotActionTypeMapper.bot_sub_types.get(
        bot_settings.subscription_type,
        BotActionTypeMapper.bot_sub_types[BotSubscriptionTypes.FREE]
    )
    subscription = True
    if sub_allowance.is_free:
        subscription_name = BotActionTypeMapper.bot_sub_types[BotSubscriptionTypes.FREE]
        subscription = False

    valid_until_subscription = '➖'
    if bot_settings.subscribe_until:
        valid_until_subscription, _ = await build_bot_settings_represent_date(
            bot_settings.subscribe_until,
            bot_settings.timezone,
            user_locale,
            format='EEEE, d MMMM Y, HH:mm'
        )

    represent_task_state = None
    current_running_action = None
    if bot_settings.global_bot_task_action_id:
        current_running_action = (
            BotActionTypeMapper.actions_names[bot_settings.bot_task_action_type].value
            if bot_settings.bot_task_action_type in BotActionTypeMapper.actions_names
            else ""
        )

        current_task_state = await redis_storage.hget_all(RedisCacheKeys.bot_active_global_task_state.format(
            bot_id=str(unique_bot_id),
            task_id=str(bot_settings.global_bot_task_action_id)
        ))
        if current_task_state:
            represent_task_state = convert_progress_to_smile(current_task_state)

    await call.message.edit_text(
        text=ButtonMainMenu.reply_text.render(
            bot_name=bot_name,
            owner=owner_id == str(call.from_user.id),
            owner_name=owner_name,
            owner_id=owner_id,
            active=True,
            subscription=subscription,
            bot_unavailable_link='https://example.com',
            subscription_name=subscription_name,
            valid_until_subscription=valid_until_subscription,
            info_greetings=bot_settings.notification.get(NotificationEnums.count_greetings, False),
            info_creatives=bot_settings.notification.get(NotificationEnums.count_creatives, False),
            count_greetings=greetings_count,
            count_creatives=creatives_count,
            info_last_mailing=bot_settings.notification.get(NotificationEnums.last_mailing, False),
            info_last_cleaning=bot_settings.notification.get(NotificationEnums.last_cleaning, False),
            geo_lang=bot_settings.notification.get(NotificationEnums.geo_lang, False),
            last_mailing_date=last_mailing_date,
            last_cleaning_date=last_cleaning_date,
            current_running_action=current_running_action,
            represent_task_state=represent_task_state,
            **bot_stats
        ),
        reply_markup=main_menu_markup(bots=bots),
        disable_web_page_preview=True
    )


@router.callback_query(F.data == "main_menu_refresh")
async def callback_main_menu_refresh(
        call: CallbackQuery,
        session: AsyncSession,
        shared_session: AsyncSession,
        state: FSMContext,
        mongo_session: AsyncIOMotorClientSession,
        redis_storage: RedisCacheRepository
):
    await call.answer(text=BaseMessages.main_statistics_refreshed.value)

    return await callback_main_menu(
        call=call,
        session=session,
        shared_session=shared_session,
        state=state,
        mongo_session=mongo_session,
        redis_storage=redis_storage,
        with_clear=True
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.SELECT_BOT_FOR_PRIME))
async def command_select_bot_for_prime_handler(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext,
        shared_session: AsyncSession,
        session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    bot = await GetBotByIdAndUserIdQuery().handle(
        bot_id=str(callback_data.uuid),
        user_id=str(call.from_user.id),
        session=shared_session
    )
    if not bot:
        return

    if bot.user_id != call.from_user.id:
        owner = await GetUserByUserIdQuery().handle(user_id=bot.user_id, session=shared_session)
        owner_name = owner.username if owner.username else owner.first_name
    else:
        owner_name = call.from_user.username if call.from_user.username else call.from_user.first_name

    await state.update_data(
        {
            FormEnums.bot_uuid: str(bot.id),
            FormEnums.bot_index: str(callback_data.index),
            FormEnums.bot_name: bot.name,
            FormEnums.bot_token: bot.token,
            FormEnums.bot_unique_bot_id: bot.unique_bot_id,
            FormEnums.created_at: str(bot.created_at),
            FormEnums.owner_id: str(bot.user_id),
            FormEnums.owner_name: str(owner_name)
        }
    )

    await callback_subscription_selection(
        call=call,
        state=state,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )


@router.callback_query(AutoAcceptableCD.filter(F.action == BotAction.NEW_EVENT))
async def command_new_event_handler(
        call: CallbackQuery,
        callback_data: AutoAcceptableCD,
        state: FSMContext,
        shared_session: AsyncSession,
        session: AsyncSession,
        redis_storage: RedisCacheRepository
):
    data = await state.get_data()
    new_event = data.get("new_event")

    bot = await GetBotByIdAndUserIdQuery().handle(
        bot_id=str(callback_data.uuid),
        user_id=str(call.from_user.id),
        session=shared_session
    )
    if not bot:
        return

    if bot.user_id != call.from_user.id:
        owner = await GetUserByUserIdQuery().handle(user_id=bot.user_id, session=shared_session)
        owner_name = owner.username if owner.username else owner.first_name
    else:
        owner_name = call.from_user.username if call.from_user.username else call.from_user.first_name

    await state.update_data(
        {
            FormEnums.bot_uuid: str(bot.id),
            FormEnums.bot_index: str(callback_data.index),
            FormEnums.bot_name: bot.name,
            FormEnums.bot_token: bot.token,
            FormEnums.bot_unique_bot_id: bot.unique_bot_id,
            FormEnums.created_at: str(bot.created_at),
            FormEnums.owner_id: str(bot.user_id),
            FormEnums.owner_name: str(owner_name)
        }
    )

    if new_event:
        await wrapper_callback_new_event(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session,
            keyboard_enums=new_event
        )


async def wrapper_message_new_event(
        message: Message,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession,
        keyboard_enums: KeyboardEnums
):
    if keyboard_enums == KeyboardEnums.greeting:
        await message_main_greeting_window(message=message, session=session, state=state)
    elif keyboard_enums == KeyboardEnums.mailing:
        await message_main_mailing_window(
            message=message,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )
    elif keyboard_enums == KeyboardEnums.captcha:
        await message_main_captcha_window(message=message, session=session,
                                          shared_session=shared_session, redis_storage=redis_storage,
                                          state=state)
    elif keyboard_enums == KeyboardEnums.cleaning:
        await message_main_cleaning_window(message=message, session=session,
                                          shared_session=shared_session, redis_storage=redis_storage,
                                          state=state)
    elif keyboard_enums == KeyboardEnums.channels:
        await message_main_channels_window(message=message, state=state, session=session)
    elif keyboard_enums == KeyboardEnums.purchase:
        await message_main_purchase_window(message=message)
    elif keyboard_enums == KeyboardEnums.content_plan:
        await message_main_content_plan_window(message=message)
    elif keyboard_enums == KeyboardEnums.creatives:
        await message_main_creative_window(message=message, state=state, session=session)
    elif keyboard_enums == KeyboardEnums.settings:
        await message_main_settings_window(
            message=message,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )


async def wrapper_callback_new_event(
        call: CallbackQuery,
        state: FSMContext,
        redis_storage: RedisCacheRepository,
        session: AsyncSession,
        shared_session: AsyncSession,
        keyboard_enums: KeyboardEnums
):
    if keyboard_enums == KeyboardEnums.greeting:
        await callback_main_greeting_window(
            call=call,
            state=state,
            session=session,
        )
    elif keyboard_enums == KeyboardEnums.mailing:
        await callback_main_mailing_window(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )
    elif keyboard_enums == KeyboardEnums.captcha:
        await callback_main_captcha_window(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )
    elif keyboard_enums == KeyboardEnums.cleaning:
        await callback_main_cleaning_window(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )
    elif keyboard_enums == KeyboardEnums.channels:
        await callback_main_channels_window(call=call, state=state, session=session)
    elif keyboard_enums == KeyboardEnums.purchase:
        await callback_main_purchase_window(call=call)
    elif keyboard_enums == KeyboardEnums.content_plan:
        await callback_main_content_plan_window(call=call)
    elif keyboard_enums == KeyboardEnums.creatives:
        await callback_main_creative_window(call=call, state=state, session=session)
    elif keyboard_enums == KeyboardEnums.settings:
        await callback_main_settings_window(
            call=call,
            state=state,
            redis_storage=redis_storage,
            session=session,
            shared_session=shared_session
        )


@router.callback_query(F.data == "close_message")
async def callback_close_message(call: CallbackQuery):
    try:
        return await call.message.delete()
    except:
        pass


@router.message(Form.add_new_bot, F.text)
async def command_add_bot(message: Message, state: FSMContext, bot: Bot, shared_session: AsyncSession,
                          session: AsyncSession, redis_storage: RedisCacheRepository, store_session: AsyncSession,
                          posting_redis_storage: RedisCacheRepository, store_redis_storage: RedisCacheRepository):
    if await state.get_state() is None:
        return

    bots = await GetAllBotsByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)
    markup = back_to_markup("my_bots") if len(bots) > 0 else None

    bot_token = parser_bot_token_from_text(text=message.text)
    if is_bot_token(bot_token) is False:
        await message.answer(
            text=ValidationMessage.invalid_token.value,
            reply_markup=markup
        )
        return
    new_bot = Bot(token=bot_token, session=bot.session)
    try:
        bot_user = await new_bot.get_me()
    except TelegramUnauthorizedError:
        await message.answer(
            text=ValidationMessage.invalid_token.value,
            reply_markup=markup
        )
        return

    is_exists = await GetBotByTokenQuery().handle_for_unique_with_deleted(
        unique_bot_id=new_bot.id,
        session=shared_session
    )
    if is_exists:
        updated_bot = await UpdateBotService().update_token_overwrite(
            exists_bot=is_exists,
            user_id=str(message.chat.id),
            new_token=new_bot.token,
            bot_type=BotType.TRAFFIC,
            unique_bot_id=new_bot.id,
            session=shared_session,
            posting_redis_storage=posting_redis_storage,
            store_session=store_session,
            store_redis_storage=store_redis_storage
        )
        if updated_bot:
            bots = (*bots, updated_bot)
    else:
        await CreateBotService().handle(
            name=bot_user.username,
            user_id=str(message.from_user.id),
            token=bot_token,
            bot_type=BotType.TRAFFIC,
            unique_bot_id=bot_user.id,
            session=shared_session
        )

        bots = await GetAllBotsByUserIdQuery().handle(user_id=str(message.from_user.id), session=shared_session)

    await new_bot.delete_webhook(drop_pending_updates=True)
    try:
        await new_bot.set_webhook(
            settings.OTHER_BOTS_URL.format(bot_token=bot_token),
            drop_pending_updates=True,
            allowed_updates=[
                "message",
                "edited_message",
                "channel_post",
                "edited_channel_post",
                "inline_query",
                "chosen_inline_result",
                "callback_query",
                "shipping_query",
                "pre_checkout_query",
                "poll",
                "poll_answer",
                "my_chat_member",
                "chat_member",
                "chat_join_request"
            ]
        )
    except TelegramRetryAfter as e:
        await asyncio.sleep(e.retry_after)
        await new_bot.set_webhook(
            settings.OTHER_BOTS_URL.format(bot_token=bot_token),
            drop_pending_updates=True,
            allowed_updates=[
                "message",
                "edited_message",
                "channel_post",
                "edited_channel_post",
                "inline_query",
                "chosen_inline_result",
                "callback_query",
                "shipping_query",
                "pre_checkout_query",
                "poll",
                "poll_answer",
                "my_chat_member",
                "chat_member",
                "chat_join_request"
            ]
        )

    await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(new_bot.id),
        session=session,
        shared_session=shared_session
    )
    await GetCaptchaPostByIdQuery(redis_storage).handle(
        bot_id=str(new_bot.id),
        session=session,
        shared_session=shared_session
    )
    await state.set_state(None)
    await message.answer(text=BaseMessages.success_add_bot_message.format(bot_username=bot_user.username))
    await menu_my_bots(message=message, shared_session=shared_session, bots=bots)


@router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery, shared_session: AsyncSession):
    order_id = pre_checkout_query.invoice_payload
    order = await GetOrderByIdQuery().handle(
        id_=str(order_id),
        session=shared_session
    )
    if order.is_created():
        await pre_checkout_query.answer(ok=True)
    else:
        await pre_checkout_query.answer(ok=False, error_message=BaseMessages.already_paid.value)


@router.message(F.successful_payment)
async def success_payment_handler(message: Message, redis_storage: RedisCacheRepository,
                                  session: AsyncSession, shared_session: AsyncSession):
    from ..child.services.handle_payments import handle_tg_stars_payment
    order_id = message.successful_payment.invoice_payload
    tg_charge_id = message.successful_payment.telegram_payment_charge_id
    provider_charge_id = message.successful_payment.provider_payment_charge_id
    await handle_tg_stars_payment(
        order_id=order_id,
        tg_charge_id=tg_charge_id,
        provider_charge_id=provider_charge_id,
        redis_storage=redis_storage,
        session=session,
        shared_session=shared_session
    )
