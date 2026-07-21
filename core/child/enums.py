from enum import StrEnum


class UserRequestHandlerStrategy(StrEnum):
    first_join = 'first_join'
    second_join = 'second_join'
    channel_joined = 'channel_joined'
    leaved_channel = 'leaved_channel'
    bot_talk = 'bot_talk'


class ActionsEnum(StrEnum):
    SEND_CAPTCHA_POST = 'send_captcha_post'
    SEND_DEFAULT_MESSAGE = 'send_default_message'
    ANALYZE_USER = 'analyze_user'
    SEND_MAILING_MESSAGE = 'send_mailing_message'
    DELETE_MESSAGE = 'delete_message'
