from core.child.message_bank import BaseMessages as ChildBaseMessages
from core.main.buttons import ButtonApproveAll
from core.main.tools import BotActionTypeMapper
from domain.bulk_requests import RequestsHandleTypeChoices


def mailing_error_message(id_: str, bot_name: str, bot_task_action_type: str, represent_date: str) -> str:
    return ChildBaseMessages.global_action_already_running_mailing.format(
        mailing_id=id_,
        bot_name=bot_name,
        date=represent_date,
        action_type=(
            BotActionTypeMapper.actions_names[bot_task_action_type].value
            if bot_task_action_type in BotActionTypeMapper.actions_names
            else ""
        )
    )


def admin_mailing_error_message(id_: str, bot_name: str, bot_task_action_type: str, represent_date: str) -> str:
    return ChildBaseMessages.global_action_already_running_admin_mailing.format(
        mailing_id=id_,
        bot_name=bot_name,
        date=represent_date,
        action_type=(
            BotActionTypeMapper.actions_names[bot_task_action_type].value
            if bot_task_action_type in BotActionTypeMapper.actions_names
            else ""
        )
    )


def mailing_started_message(id_: str, bot_name: str, represent_date: str) -> str:
    return ChildBaseMessages.global_action_started_mailing.format(
        mailing_id=id_,
        bot_name=bot_name,
        date=represent_date
    )


def admin_mailing_started_message(id_: str, bot_name: str, represent_date: str) -> str:
    return ChildBaseMessages.global_action_started_admin_mailing.format(
        mailing_id=id_,
        bot_name=bot_name,
        date=represent_date
    )


def analyze_error_message(id_: str, bot_name: str, bot_task_action_type: str, represent_date: str) -> str:
    return ChildBaseMessages.analyze_cannot_run_text.format(
            analyze_id=id_,
            bot_name=bot_name,
            date=represent_date,
            action_type=(
                BotActionTypeMapper.actions_names[bot_task_action_type].value
                if bot_task_action_type in BotActionTypeMapper.actions_names
                else ""
            )
        )


def cleaning_error_message(
    id_: str,
    bot_name: str,
    cleaning_type: str,
    bot_task_action_type: str,
    represent_date: str,
    is_regular: bool = False
) -> str:
    return ChildBaseMessages.global_action_already_running_cleaning.format(
        cleaning_id=id_,
        bot_name=bot_name,
        date=represent_date,
        cleaning_type=(
            BotActionTypeMapper.cleaning_names[cleaning_type].value
            if cleaning_type in BotActionTypeMapper.cleaning_names
            else ""
        ),
        regular_name=(
            BotActionTypeMapper.regular_cleaning_names.get(
                is_regular,
                BotActionTypeMapper.regular_cleaning_names[False]
            ).value
        ),
        action_type=(
            BotActionTypeMapper.actions_names[bot_task_action_type].value
            if bot_task_action_type in BotActionTypeMapper.actions_names
            else ""
        )
    )


def cleaning_started_message(id_: str, bot_name: str, represent_date: str, cleaning_type: str,
                             is_regular: bool = False) -> str:
    return ChildBaseMessages.global_action_started_cleaning.format(
        cleaning_id=id_,
        bot_name=bot_name,
        date=represent_date,
        cleaning_type=(
            BotActionTypeMapper.cleaning_names[cleaning_type].value
            if cleaning_type in BotActionTypeMapper.cleaning_names
            else ""
        ),
        regular_name=(
            BotActionTypeMapper.regular_cleaning_names.get(
                is_regular,
                BotActionTypeMapper.regular_cleaning_names[False]
            ).value
        ),
    )


def bulk_request_started_message(id_: str, bot_name: str, represent_date: str, bulk_request_type: str,
                                 limit_subscription_approve: int, pending_number: int, channel_name: str,
                                 is_regular: bool = False) -> str:
    limit_subscription_approve_text = limit_subscription_approve
    if limit_subscription_approve is None or limit_subscription_approve <= 0:
        limit_subscription_approve_text = ButtonApproveAll.text.lower()

    if bulk_request_type == RequestsHandleTypeChoices.APPROVE_ALL:
        return ChildBaseMessages.global_action_started_bulk_request.format(
            bulk_request_id=id_,
            bot_name=bot_name,
            channel_name=channel_name,
            date=represent_date,
            bulk_request_type=(
                BotActionTypeMapper.bulk_request_names[bulk_request_type].value
                if bulk_request_type in BotActionTypeMapper.bulk_request_names
                else ""
            ),
            regular_name=(
                BotActionTypeMapper.regular_cleaning_names.get(
                    is_regular,
                    BotActionTypeMapper.regular_cleaning_names[False]
                ).value
            ),
            pending_number=pending_number,
            approve_number=limit_subscription_approve_text
        )
    return ChildBaseMessages.global_action_started_default_bulk_request.format(
            bulk_request_id=id_,
            bot_name=bot_name,
            channel_name=channel_name,
            date=represent_date,
            bulk_request_type=(
                BotActionTypeMapper.bulk_request_names[bulk_request_type].value
                if bulk_request_type in BotActionTypeMapper.bulk_request_names
                else ""
            ),
            regular_name=(
                BotActionTypeMapper.regular_cleaning_names.get(
                    is_regular,
                    BotActionTypeMapper.regular_cleaning_names[False]
                ).value
            ),
            pending_number=pending_number
        )


def bulk_request_error_message(
    id_: str,
    bot_name: str,
    represent_date: str,
    bulk_request_type: str,
    bot_task_action_type: str,
    channel_name: str,
    is_regular: bool = False
) -> str:
    message = ChildBaseMessages.global_action_already_running_bulk_request
    if bulk_request_type != RequestsHandleTypeChoices.APPROVE_ALL:
        message = ChildBaseMessages.global_action_already_running_default_bulk_request
    return message.format(
        bulk_request_id=id_,
        bot_name=bot_name,
        date=represent_date,
        channel_name=channel_name,
        bulk_request_type=(
            BotActionTypeMapper.bulk_request_names[bulk_request_type].value
            if bulk_request_type in BotActionTypeMapper.bulk_request_names
            else ""
        ),
        regular_name=(
            BotActionTypeMapper.regular_cleaning_names.get(
                is_regular,
                BotActionTypeMapper.regular_cleaning_names[False]
            ).value
        ),
        action_type=(
            BotActionTypeMapper.actions_names[bot_task_action_type].value
            if bot_task_action_type in BotActionTypeMapper.actions_names
            else ""
        )
    )
