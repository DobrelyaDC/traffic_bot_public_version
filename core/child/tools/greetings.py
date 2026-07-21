import json
import typing

from aiogram import Bot
from aiogram.types import Message

from application.services.query.bots.get_bots_by_id import GetBotByTokenQuery
from core.child.tools.base import clear_messages_from_bot, get_redis_connection_storage, build_sql_all_sessions
from core.main.tools import CaptchaPost, GreetingPost, set_bot_greetings_cache, init_bot_greetings_from_dict, \
    GreetingEnums, CaptchaEnums, _GREETING_DEFAULT_OBJ
from domain.settings import SubscriptionType
from infrastructure.services.redis_cache import RedisCacheRepository, RedisCacheKeys


def find_chain_greetings(chain_link, all_greetings, sub_allowance: SubscriptionType):
    empty_dict = "{}"
    greetings_data = ""
    if sub_allowance.branches is False:
        greetings_data = all_greetings.get(_GREETING_DEFAULT_OBJ, empty_dict)
    else:
        if chain_link is not None:
            for k, v in all_greetings.items():
                if chain_link in k:
                    greetings_data = v
                    break
        if not greetings_data:
            greetings_data = all_greetings.get(_GREETING_DEFAULT_OBJ, empty_dict)
    greetings = json.loads(greetings_data) if isinstance(greetings_data, str) else greetings_data
    return greetings


async def get_bot_greetings_with_connections(
    bot_id,
    sub_allowance: SubscriptionType,
    is_async: bool = True,
    chain_link: typing.Optional[str] = None,
) -> dict[str, list[GreetingPost]] | None:
    from application.services.query.greetings.get_greetings import GetAllGreetingsByBotIdQuery

    base_storage, redis_storage = get_redis_connection_storage(is_async=is_async)
    chain_link = _GREETING_DEFAULT_OBJ if chain_link is None else chain_link
    greetings_key = RedisCacheKeys.bot_greetings.format(bot_id=bot_id)
    all_greetings = await redis_storage.hgetall(greetings_key)

    greetings = find_chain_greetings(chain_link, all_greetings, sub_allowance)

    if greetings.get("exists") is False or greetings is {}:
        return
    if greetings:
        return init_bot_greetings_from_dict(greetings)
    else:
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            bot = await GetBotByTokenQuery().handle_for_unique_id(
                unique_bot_id=str(bot_id),
                session=shared_session
            )
            if bot:
                # get chain id here and pass to greetings_from_db and also set default greetings
                greetings_from_db = await GetAllGreetingsByBotIdQuery().get_all_chains(
                    bot_id=str(bot.id),
                    session=session
                )
                if greetings_from_db:
                    all_greetings = await set_bot_greetings_cache(
                        bot_id=bot_id,
                        greetings=greetings_from_db,
                        redis_storage=redis_storage
                    )
                    all_greetings = find_chain_greetings(chain_link, all_greetings, sub_allowance)
                    return init_bot_greetings_from_dict(all_greetings)
                else:
                    # Set as never exists
                    await redis_storage.hset(
                        RedisCacheKeys.bot_greetings.format(
                            bot_id=bot_id
                        ),
                        items={chain_link: json.dumps({"exists": False})},
                        expiration=None
                    )
    return None


async def add_user_captcha_post_msg_id_in_cache(bot_id: str, user_id: str, message_id: str,
                                                   redis_storage: RedisCacheRepository):
    await redis_storage.lpush(
        RedisCacheKeys.user_captcha_msg_id.format(bot_id=bot_id, user_id=user_id),
        message_id,
        expiration=60 * 60 * 48
    )


async def handle_captcha_buttons_stats(
    message: Message,
    bot: Bot,
    captcha_post: CaptchaPost,
    redis_storage: RedisCacheRepository
):
    if captcha_post.buttons_stats and str(message.text) in captcha_post.buttons_stats:
        await redis_storage.hincrby(
            RedisCacheKeys.bot_captcha_stats.format(bot_id=bot.id),
            nested_key=str(str(message.text))
        )
        msg_ids_to_clear = await redis_storage.get_list(
            RedisCacheKeys.user_captcha_msg_id.format(
                bot_id=bot.id,
                user_id=str(message.from_user.id)
            )
        )
        if msg_ids_to_clear:
            msg_ids_to_clear = msg_ids_to_clear + [message.message_id]
        else:
            msg_ids_to_clear = [message.message_id]
        await clear_messages_from_bot(msg_ids_to_clear, bot=bot, chat_id=str(message.from_user.id))
        await redis_storage.delete(
            RedisCacheKeys.user_captcha_msg_id.format(
                bot_id=bot.id,
                user_id=str(message.from_user.id)
            )
        )


class UserRequestMessageHandler:
    def __init__(
            self,
            bot_id,
            bot_token,
            action_type: GreetingEnums,
            greetings: dict[str, list[GreetingPost]],
            captcha_message: CaptchaPost,
            request_time_diff,
            sub_allowance: SubscriptionType
    ):
        self.bot_id = bot_id
        self.bot_token = bot_token
        self.action_type = action_type
        self.captcha_message = captcha_message
        self.greetings = greetings or dict()
        self.request_time_diff = request_time_diff
        self.sub_allowance = sub_allowance

    def _order_by_id(self, target: typing.List) -> typing.List:
        return sorted(target, key=lambda x: x.order_id)

    def _get_sorted_greetings(self, greeting_type: GreetingEnums) -> list:
        return self._order_by_id(self.greetings.get(greeting_type, []))

    def _handle_special_cases(self, repeat_request_greetings, after_request_greetings):
        if repeat_request_greetings:
            return repeat_request_greetings
        else:
            if isinstance(self.captcha_message, CaptchaPost):
                # if captcha is off and user sub not allow captcha off we still process captcha
                if self.captcha_message.is_off() and self.sub_allowance.off_captcha is False:
                    after_request_greetings.insert(0, self.captcha_message)
                elif self.captcha_message.is_active():
                    if self.captcha_message.status == CaptchaEnums.before_greeting:
                        after_request_greetings.insert(0, self.captcha_message)
                    elif self.captcha_message.status == CaptchaEnums.after_greeting:
                        if self.sub_allowance.off_captcha is False:
                            after_request_greetings.insert(0, self.captcha_message)
                        else:
                            after_request_greetings.insert(self.captcha_message.send_after_message_num,
                                                           self.captcha_message)
            return after_request_greetings

    def collect_queue(self):
        if self.action_type in [GreetingEnums.after_request, GreetingEnums.repeat_request]:
            repeat_request_greetings = self._get_sorted_greetings(GreetingEnums.repeat_request)
            after_request_greetings = self._get_sorted_greetings(GreetingEnums.after_request)
            repeat_request_greetings = list(
                greeting
                for greeting in repeat_request_greetings
                if greeting.repeat_joined
                and self.request_time_diff
                and greeting.repeat_joined >= self.request_time_diff
            )
            return self._handle_special_cases(repeat_request_greetings, after_request_greetings)
        elif self.action_type in [GreetingEnums.after_joined, GreetingEnums.goodbye, GreetingEnums.auto_answer]:
            return self._get_sorted_greetings(self.action_type)
        return []

    def find_captcha_index(self, queue):
        for idx, item in enumerate(queue):
            if isinstance(item, CaptchaPost):
                return idx
        return None
