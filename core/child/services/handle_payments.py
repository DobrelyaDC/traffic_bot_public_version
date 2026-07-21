import datetime
from contextlib import suppress
from dataclasses import asdict
from zoneinfo import ZoneInfo

from babel import Locale
from babel.dates import format_datetime
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.command.bots.update_bot_settings import UpdateSettingService
from application.services.command.orders.update_order import UpdateOrderService
from application.services.command.users.update_user import UpdateUserService
from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetBotByTokenQuery
from application.services.query.orders.get_order import GetOrderByIdQuery
from application.services.query.users.get_user import GetUserByUserIdQuery
from core.child.notifications import notify_on_action
from core.child.tools import (
    get_redis_connection_storage,
    get_user_locale, build_sql_all_sessions, update_bot_settings_in_cache, BotSettings
)
from core.main.message_bank import BaseMessages
from core.main.tools import BotActionTypeMapper
from core.main.utils import async_get_bot_from_token
from domain.orders import PaymentSystemChoices
from domain.settings import BotSubscriptionTypes
from infrastructure.services.payments.cryptomus.dto import \
    WebhookData as CryptomusWebhookData
from infrastructure.services.payments.liqpay.dto import \
    WebhookData as LiqPayWebhookData
from infrastructure.services.redis_cache import RedisCacheRepository
from shared_globals import i18n


async def fetch_bot_settings(bot_unique_id, redis_storage, session, shared_session):
    bot_settings = await GetBotSettingsByIdQuery(redis_storage).handle(
        bot_id=str(bot_unique_id),
        session=session,
        shared_session=shared_session
    )
    return bot_settings


def get_prime(x: float, package: str) -> float:
    if package == BotSubscriptionTypes.PRIME_PRO:
        return x / 3
    elif package == BotSubscriptionTypes.PRIME_BUSINESS:
        return x / 6


def get_prime_pro(x: float, package: str) -> float:
    if package == BotSubscriptionTypes.PRIME:
        return x * 3
    elif package == BotSubscriptionTypes.PRIME_BUSINESS:
        return x / 2


def get_prime_business(x: float, package: str) -> float:
    if package == BotSubscriptionTypes.PRIME:
        return x * 6
    elif package == BotSubscriptionTypes.PRIME_PRO:
        return x * 2


async def process_bot_settings(
    bot_id,
    bot_settings,
    bot_unique_bot_id,
    subscription_type,
    order,
    user_locale,
    session,
    redis_storage
):
    build_from_current = {
        BotSubscriptionTypes.PRIME_BUSINESS: get_prime_business,
        BotSubscriptionTypes.PRIME_PRO: get_prime_pro,
        BotSubscriptionTypes.PRIME: get_prime,
    }
    if bot_settings.first_subscribe is True:
        subscribe_until = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=order.extend_days)
    else:
        if bot_settings.subscription_type == subscription_type:
            subscribe_until = (
                bot_settings.subscribe_until + datetime.timedelta(days=order.extend_days)
                if bot_settings.subscribe_until >= datetime.datetime.now(datetime.UTC)
                else datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=order.extend_days)
            )
        elif bot_settings.subscribe_until <= datetime.datetime.now(datetime.UTC):
            subscribe_until = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=order.extend_days)
        else:
            current_subscription_type = bot_settings.subscription_type
            target_subscription_type = subscription_type
            remaining_seconds = (bot_settings.subscribe_until - datetime.datetime.now(datetime.UTC)).total_seconds()
            extend_seconds = build_from_current[current_subscription_type](remaining_seconds, target_subscription_type)
            subscribe_until = datetime.datetime.now(datetime.UTC) + datetime.timedelta(
                seconds=(
                        datetime.timedelta(days=order.extend_days) + datetime.timedelta(seconds=extend_seconds)
                ).total_seconds()
            )

    date = format_datetime(subscribe_until.astimezone(ZoneInfo(bot_settings.timezone)),
                           format='HH:mm, d MMM Y', locale=Locale(user_locale))
    new_data = {
        "subscription_type": subscription_type,
        "subscribe_until": subscribe_until,
        "first_subscribe": False,
    }
    bot_settings.subscription_type = subscription_type
    bot_settings.subscribe_until = subscribe_until
    bot_settings.first_subscribe = False
    bot_settings = BotSettings(**bot_settings.model_dump())
    await UpdateSettingService().update_specific_fields(
        bot_id_=str(bot_id),
        data=new_data,
        session=session
    )
    await update_bot_settings_in_cache(
        bot_id=str(bot_unique_bot_id),
        bot_settings=bot_settings.to_dict(),
        redis_storage=redis_storage
    )
    return date


async def send_success_message(order, new_date, subscription_type, user_locale, bot_from_db):
    from core_settings import settings

    with i18n.context(), i18n.use_locale(user_locale or 'uk'):
        text = BaseMessages.success_payment_subscription.format(
            days=int(order.extend_days),
            subscription=BotActionTypeMapper.bot_sub_types[subscription_type],
            bot_name=bot_from_db.name,
            represent_date=new_date
        )
        bot = await async_get_bot_from_token(bot_from_db.token)
        main_bot = await async_get_bot_from_token(settings.API_KEY)
        await notify_on_action(
            bot=bot,
            chat_id=order.user_id,
            message=text
        )
        for admin in settings.ADMINS:
            await notify_on_action(
                bot=main_bot,
                chat_id=admin,
                message=f"Оплата прошла успешно для {bot_from_db.id} до {new_date}"
            )


async def send_failed_message(order, subscription_type, user_locale, bot_from_db):
    with i18n.context(), i18n.use_locale(user_locale or 'uk'):
        text = BaseMessages.failed_payment_subscription.format(
            days=int(order.extend_days),
            subscription=BotActionTypeMapper.bot_sub_types[subscription_type],
            bot_name=bot_from_db.name,
        )
        bot = await async_get_bot_from_token(bot_from_db.token)
        await notify_on_action(
            bot=bot,
            chat_id=order.user_id,
            message=text
        )


async def handle_referral(order, user_id, shared_session):
    user = await GetUserByUserIdQuery().handle(
        user_id=user_id,
        session=shared_session
    )
    if user.referral_user_id:
        ref_user = await GetUserByUserIdQuery().handle(
            user_id=user.referral_user_id,
            session=shared_session
        )
        if ref_user.referral_percent > 0:
            new_balance = order.total_price * (ref_user.referral_percent / 100)
            await UpdateUserService().increment_balance(
                user_id=str(ref_user.user_id),
                balance=new_balance,
                session=shared_session
            )


async def handle_cryptomus_payment(
    payment_data: CryptomusWebhookData,
    trn_arg: str = 'uuid',
    payment_system: PaymentSystemChoices = PaymentSystemChoices.CRYPTOMUS
):
    base_storage, redis_storage = get_redis_connection_storage()
    sessionmaker, shared_sessionmaker = build_sql_all_sessions()
    async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
        if payment_data.order_id:
            order = await GetOrderByIdQuery().handle(
                id_=str(payment_data.order_id),
                session=shared_session
            )
            if payment_data.is_success():
                order.set_success(
                    payment_system=payment_system,
                    transaction_id=str(getattr(payment_data, trn_arg)),
                    payment_data=asdict(payment_data)
                )
            elif payment_data.is_failed():
                order.set_failed(
                    payment_system=payment_system,
                    transaction_id=str(getattr(payment_data, trn_arg)),
                    payment_data=asdict(payment_data)
                )
            updated = await UpdateOrderService().update(
                data=order.model_dump(),
                session=shared_session
            )
            user_locale = await get_user_locale(order.user_id)
            bot_id = order.items_data['bot_id']
            bot_unique_id = order.items_data['bot_unique_id']
            subscription_type = BotSubscriptionTypes(order.items_data['subscription_type'])
            new_date = None
            if updated and payment_data.is_success():
                bot_settings = await fetch_bot_settings(bot_unique_id, redis_storage, session, shared_session)
                new_date = await process_bot_settings(
                    str(bot_id),
                    bot_settings,
                    bot_unique_id,
                    subscription_type,
                    order,
                    user_locale,
                    session,
                    redis_storage
                )
            bot_from_db = await GetBotByTokenQuery().handle_for_unique_id(
                unique_bot_id=str(bot_unique_id),
                session=shared_session
            )
            if bot_from_db:
                with suppress(Exception):
                    if payment_data.is_success():
                        await send_success_message(order, new_date, subscription_type, user_locale, bot_from_db)
                        # handle referral
                        await handle_referral(
                            order,
                            bot_from_db.user_id,
                            shared_session=shared_session
                        )
                    else:
                        await send_failed_message(order, subscription_type, user_locale, bot_from_db)


async def handle_tg_stars_payment(
    order_id: str,
    tg_charge_id: str,
    provider_charge_id: str,
    redis_storage: RedisCacheRepository,
    session: AsyncSession,
    shared_session: AsyncSession,
    payment_system: PaymentSystemChoices = PaymentSystemChoices.TG_STARS
):
    if order_id:
        order = await GetOrderByIdQuery().handle(
            id_=str(order_id),
            session=shared_session
        )
        order.set_success(
            payment_system=payment_system,
            transaction_id=tg_charge_id,
            payment_data={
                "tg_charge_id": tg_charge_id,
                "provider_charge_id": provider_charge_id,
                "order_id": order_id
            }
        )
        updated = await UpdateOrderService().update(
            data=order.model_dump(),
            session=shared_session
        )
        user_locale = await get_user_locale(order.user_id)
        bot_unique_id = order.items_data['bot_unique_id']
        bot_id = order.items_data['bot_id']
        subscription_type = BotSubscriptionTypes(order.items_data['subscription_type'])
        new_date = None
        if updated:
            bot_settings = await fetch_bot_settings(bot_unique_id, redis_storage, session, shared_session)
            new_date = await process_bot_settings(
                str(bot_id),
                bot_settings,
                bot_unique_id,
                subscription_type,
                order,
                user_locale,
                session,
                redis_storage
            )
        bot_from_db = await GetBotByTokenQuery().handle_for_unique_id(
            unique_bot_id=str(bot_unique_id),
            session=shared_session
        )
        if bot_from_db:
            with suppress(Exception):
                await send_success_message(order, new_date, subscription_type, user_locale, bot_from_db)
                # handle referral
                await handle_referral(
                    order,
                    bot_from_db.user_id,
                    shared_session=shared_session
                )


async def handle_liqpay_payment(payment_data: LiqPayWebhookData):
    return await handle_cryptomus_payment(
        payment_data,
        trn_arg='transaction_id',
        payment_system=PaymentSystemChoices.LIQPAY
    )
