from aiogram.utils.i18n import lazy_gettext as _


class BaseMessages:
    analyze_started_text = _(
        "🔎 Анализ аудитории начался!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{analyze_id}</b>"
    )
    analyze_finished_text = _(
        "🔎 Анализ аудитории завершен!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{analyze_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Кол-во активных: <b>{success_number}</b>\n"
        "⎥ Кол-во мертвых: <b>{failed_number}</b>"
    )
    analyze_stop_text = _(
        "🔎 Анализ аудитории остановлен!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{analyze_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Кол-во активных: <b>{success_number}</b>\n"
        "⎥ Кол-во мертвых: <b>{failed_number}</b>"
    )
    analyze_cannot_run_text = _(
        "🔎 Анализ аудитории не может быть запущен!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{analyze_id}</b>\n\n"
        "На боте сейчас запущена другая операция: {action_type}.\n\n"
        "Пожалуйста, дождитесь окончания текущей операции."
    )
    global_action_already_running_mailing = _(
        "📢 Рассылка не может быть запущена!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n\n"
        "На боте сейчас запущена другая операция: {action_type}.\n\n"
        "Пожалуйста, дождитесь окончания текущей операции."
    )
    global_action_already_running_admin_mailing = _(
        "📢 Админская рассылка не может быть запущена!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n\n"
        "На боте сейчас запущена другая операция: {action_type}.\n\n"
        "Пожалуйста, дождитесь окончания текущей операции."
    )
    global_action_started_mailing = _(
        "📢 Рассылка началась!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n"
    )
    global_action_success_mailing = _(
        "📢 Рассылка завершилась!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Получили: {total_received}\n"
        "⎥ Заблокировали: {total_failed}"
    )
    global_action_stopped_mailing = _(
        "📢 Рассылка остановлена!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Получили: {total_received}\n"
        "⎥ Заблокировали: {total_failed}"
    )
    global_action_started_admin_mailing = _(
        "📢 Админская рассылка началась!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n"
    )
    global_action_success_admin_mailing = _(
        "📢 Админская рассылка завершилась!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Получили: {total_received}\n"
        "⎥ Заблокировали: {total_failed}"
    )
    global_action_stopped_admin_mailing = _(
        "📢 Админская рассылка остановлена!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "ID: <b>{mailing_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Получили: {total_received}\n"
        "⎥ Заблокировали: {total_failed}"
    )
    global_action_already_running_cleaning = _(
        "🧹 Чистка не может быть запущена!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{cleaning_type}</b>\n"
        "ID: <b>{cleaning_id}</b>\n\n"
        "На боте сейчас запущена другая операция: {action_type}.\n\n"
        "Пожалуйста, дождитесь окончания текущей операции."
    )
    global_action_started_cleaning = _(
        "🧹 Чистка началась!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{cleaning_type}</b>\n"
        "ID: <b>{cleaning_id}</b>"
    )
    global_action_success_cleaning = _(
        "🧹 Чистка завершилась!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{cleaning_type}</b>\n"
        "ID: <b>{cleaning_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Удалено сообщений: {total_deleted}"
    )
    global_action_stopped_cleaning = _(
        "🧹 Чистка остановлена!\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{cleaning_type}</b>\n"
        "ID: <b>{cleaning_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Удалено сообщений: {total_deleted}"
    )
    global_action_already_running_bulk_request = _(
        "🕹️ Прием заявок не может быть запущен на канале <b>{channel_name}</b>!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "На боте сейчас запущена другая операция: {action_type}.\n\n"
        "Пожалуйста, дождитесь окончания текущей операции."
    )
    global_action_already_running_default_bulk_request = _(
        "🕹️ Обработка заявок не может быть запущена на канале <b>{channel_name}</b>!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "На боте сейчас запущена другая операция: {action_type}.\n\n"
        "Пожалуйста, дождитесь окончания текущей операции."
    )
    global_action_started_bulk_request = _(
        "🕹️ Начался прием заявок на канале <b>{channel_name}</b>!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "Кол-во мест: <b>{approve_number}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "⎥ Кол-во заявок: {pending_number}\n"
    )
    global_action_started_default_bulk_request = _(
        "🕹️ Началась обработка заявок на канале <b>{channel_name}</b>!\n"
        "📆 <b>{date}</b>\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "⎥ Кол-во заявок: {pending_number}"
    )
    global_action_success_bulk_request = _(
        "🕹️ Прием заявок на канале <b>{channel_name}</b> закончился.\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "Кол-во мест: <b>{approve_number}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Кол-во заявок: <b>{pending_number}</b>\n"
        "⎥ Кол-во успешных: <b>{joined_number}</b>\n"
        "⎥ Пропущеные: <b>{missed_number}</b>"
    )
    global_action_success_default_bulk_request = _(
        "🕹️ Закончилась обработка заявок на канале <b>{channel_name}</b>.\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Кол-во заявок: <b>{pending_number}</b>\n"
        "⎥ Кол-во успешных: <b>{joined_number}</b>\n"
        "⎥ Пропущеные: <b>{missed_number}</b>"
    )
    global_action_stopped_bulk_request = _(
        "🕹️ Прием заявок на канале {channel_name} был прерван.\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "Кол-во мест: <b>{approve_number}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Кол-во заявок: <b>{pending_number}</b>\n"
        "⎥ Кол-во успешных: <b>{joined_number}</b>\n"
        "⎥ Пропущеные: <b>{missed_number}</b>\n"
        "⎥ В ожидании: <b>{left_number}</b>"
    )
    global_action_stopped_default_bulk_request = _(
        "🕹️ Обработка заявок на канале <b>{channel_name}</b> был прервана.\n\n"
        "Бот: <b>@{bot_name}</b>\n"
        "Тип: <b>{regular_name}</b>\n"
        "Действие: <b>{bulk_request_type}</b>\n"
        "ID: <b>{bulk_request_id}</b>\n\n"
        "🏳️ Старт: <b>{start_date}</b>\n"
        "🏁 Финиш: <b>{finish_date}</b>\n"
        "🏴 Продолжительность: <b>{total_run_diff}</b>\n\n"
        "⎥ Кол-во заявок: {pending_number}\n"
        "⎥ Кол-во успешных: {joined_number}\n"
        "⎥ Пропущеные: {missed_number}"
    )
    subscribe_expire_text = _(
        "🔸 <b>Внимание!</b>\n"
        "Подписка на <b>@{bot_name}</b> истекает через <b>{days}</b> {day_prefix}.\n"
        "Чтобы продлить тариф, воспользуйтесь командой /prime\n\n"
        "Подписка действует до {represent_date}"
    )
    subscribe_expire_day_prefix_text = _("день")
    subscribe_expire_days_prefix_text = _("дней")
    subscribe_expire_end_days_prefix_text = _("дня")
    cleaning_suggest_one_day = _(
        "🧹 <b>Не забудьте воспользоваться чисткой!</b>\n\n"
        "Бот: @{bot_name}\n\n"
        "Прошло <b>24 часа</b> с момента последний чистки на боте.\n"
        "Напоминаем, что Telegram позволяет удалять сообщения только за последние 48 часов.\n\n"
        "Для быстрого доступа, воспользуйтесь командой /clean"
    )
    cleaning_suggest_forty_hours = _(
        "🧹 <b>Не забудьте воспользоваться чисткой!</b>\n\n"
        "Бот: @{bot_name}\n\n"
        "Прошло <b>40 часов</b> с момента последний чистки на боте.\n"
        "Напоминаем, что Telegram позволяет удалять сообщения только за последние 48 часов.\n\n"
        "Для быстрого доступа, воспользуйтесь командой /clean"
    )
