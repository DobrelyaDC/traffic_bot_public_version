from aiogram.utils.i18n import lazy_gettext as _
from babel.support import LazyProxy
from jinja2 import Template

from . import jinja_env


class ButtonBase:
    text: str
    reply_text: str = ''

    @classmethod
    def to_button(cls) -> dict:
        return {
            'text': str(cls.text)
        }


class ButtonStart(ButtonBase):
    text = "start"
    reply_text: Template = jinja_env.get_template("start.html")


class ButtonMainMenu(ButtonBase):
    text = "menu"
    reply_text: Template = jinja_env.get_template("main_menu.html")


class ButtonCreativeMainMenu(ButtonBase):
    text = "creatives"
    reply_text: Template = jinja_env.get_template("creative_main_menu.html")


class ButtonChannelsMainMenu(ButtonBase):
    text = "channels"
    reply_text: Template = jinja_env.get_template("channels_main_menu.html")


class ButtonCaptchaMainMenu(ButtonBase):
    text = "captcha"
    reply_text: Template = jinja_env.get_template("captcha_main_menu.html")


class ButtonGreetingMainMenu(ButtonBase):
    text = "greeting"
    reply_text: Template = jinja_env.get_template("greeting_main_menu.html")


class ButtonMailingMainMenu(ButtonBase):
    text = "mailing"
    reply_text: Template = jinja_env.get_template("mailing_main_menu.html")


class ButtonCleaningMainMenu(ButtonBase):
    text = "cleaning"
    reply_text: Template = jinja_env.get_template("cleaning_main_menu.html")


class ButtonCaptchaAboveMessage(ButtonBase):
    text = "captcha"
    reply_text: Template = jinja_env.get_template("captcha_above_this_message.html")


class ButtonAllScheduledMailings(ButtonBase):
    text = "all_scheduled_mailings"
    reply_text: Template = jinja_env.get_template("all_scheduled_mailings.html")


class ButtonAllScheduledCleanings(ButtonBase):
    text = "all_scheduled_cleanings"
    reply_text: Template = jinja_env.get_template("all_scheduled_cleanings.html")


class ButtonPartners(ButtonBase):
    text = "partners"
    reply_text: Template = jinja_env.get_template("partners.html")


class ButtonAllScheduledBulkRequests(ButtonBase):
    text = "all_scheduled_bulk_requests"
    reply_text: Template = jinja_env.get_template("all_scheduled_bulk_requests.html")


class ButtonCaptchaWhenToSendMenu(ButtonBase):
    text = "captcha"
    reply_text: Template = jinja_env.get_template("captcha_when_to_send_menu.html")


class ButtonMessageSchedule(ButtonBase):
    text = "message_schedule"
    reply_text: Template = jinja_env.get_template("create_message_schedule.html")


class ButtonCleaningSchedule(ButtonBase):
    text = "cleaning_schedule"
    reply_text: Template = jinja_env.get_template("create_cleaning_schedule.html")


class ButtonCaptchaStatistics(ButtonBase):
    text = "statistics"
    reply_text: Template = jinja_env.get_template("captcha_statistics.html")


class ButtonUrlButtons(ButtonBase):
    text = "buttons"
    reply_text: Template = jinja_env.get_template("add_url_buttons.html")


class ButtonReplyButtons(ButtonBase):
    text = "buttons"
    reply_text: Template = jinja_env.get_template("add_reply_buttons.html")


class ButtonAddBot(ButtonBase):
    text: LazyProxy = _("➕ Добавить бота")
    reply_text: Template = jinja_env.get_template("add_new_bot.html")


class ButtonAvailableGreetingTypes(ButtonBase):
    text: LazyProxy = _("greeting_types")
    reply_text: Template = jinja_env.get_template("available_greeting_types.html")


class ButtonChannelManage(ButtonBase):
    text: LazyProxy = _("channel_manage")
    reply_text: Template = jinja_env.get_template("channel_manage.html")


class ButtonChoiceSubscriptionType(ButtonBase):
    text: LazyProxy = _("subscription_type")
    reply_text: Template = jinja_env.get_template("choice_subscription_type.html")


class ButtonContentPlanMailing(ButtonBase):
    text: LazyProxy = _("content_plan_mailing")
    reply_text: Template = jinja_env.get_template("content_plan_mailing.html")


class ButtonContentPlanBulkRequestInfo(ButtonBase):
    text: LazyProxy = _("content_plan_bulk_request")
    reply_text: Template = jinja_env.get_template("bulk_request_description.html")


class ButtonContentPlanCleaning(ButtonBase):
    text: LazyProxy = _("content_plan_cleaning")
    reply_text: Template = jinja_env.get_template("content_plan_cleaning.html")


class ButtonContentPlanBulkRequest(ButtonBase):
    text: LazyProxy = _("content_plan_bulk_request")
    reply_text: Template = jinja_env.get_template("content_plan_bulk_request.html")


class ButtonScheduleBulkRequest(ButtonBase):
    text: LazyProxy = _("schedule_bulk_request")
    reply_text: Template = jinja_env.get_template("schedule_bulk_request.html")


class ButtonHelp(ButtonBase):
    text: LazyProxy = _("help")
    reply_text: Template = jinja_env.get_template("help.html")


class ButtonWin(ButtonBase):
    text: LazyProxy = _("win")
    reply_text: Template = jinja_env.get_template("win.html")


class ButtonAddCreative(ButtonBase):
    text: LazyProxy = _("Добавить креатив ➕")


class ButtonAddChannel(ButtonBase):
    text: LazyProxy = _("➕ Добавить канал")


class ButtonEditPostMedia(ButtonBase):
    text: LazyProxy = _("Изменить медиа")


class ButtonAddExtraMedia(ButtonBase):
    text: LazyProxy = _("Добавить медиа")


class ButtonEditMedia(ButtonBase):
    text: LazyProxy = _("Редактировать альбом")


class ButtonBack(ButtonBase):
    text: LazyProxy = _("❮ Назад")


class ButtonDuplicate(ButtonBase):
    text: LazyProxy = _("Дублировать")


class ButtonDateWithPic(ButtonBase):
    text: LazyProxy = _("Дата: {pic}")


class ButtonChangeOrder(ButtonBase):
    text: LazyProxy = _("Изменить порядок")


class ButtonChangeEmail(ButtonBase):
    text: LazyProxy = _("Изменить email")


class ButtonPayByBonus(ButtonBase):
    text: LazyProxy = _("Оплатить бонусами")


class ButtonSubscriptionPayment(ButtonBase):
    text: LazyProxy = _("💰 Оплата подписки")


class ButtonPay(ButtonBase):
    text: LazyProxy = _("Оплатить")


class ButtonPayCrypto(ButtonBase):
    text: LazyProxy = _("Оплатить криптовалютой")


class ButtonPayByCard(ButtonBase):
    text: LazyProxy = _("Оплатить картой")


class ButtonAllIntervals(ButtonBase):
    text: LazyProxy = _("Все интервалы")


class ButtonDisable(ButtonBase):
    text: LazyProxy = _("Выключить")


class ButtonAfterRequest(ButtonBase):
    text: LazyProxy = _("После заявки")


class ButtonAfterCaptcha(ButtonBase):
    text: LazyProxy = _("После капчи")


class ButtonDeclineAll(ButtonBase):
    text: LazyProxy = _("Отклонять всех")


class ButtonBusinessHours(ButtonBase):
    text: LazyProxy = _("Часы приема")


class ButtonEveryday(ButtonBase):
    text: LazyProxy = _("Каждый день")


class ButtonEveryOtherDay(ButtonBase):
    text: LazyProxy = _("Через день")


class ButtonSave(ButtonBase):
    text: LazyProxy = _("Сохранить")


class ButtonApproveAll(ButtonBase):
    text: LazyProxy = _("Принять всех")


class ButtonRefreshTime(ButtonBase):
    text: LazyProxy = _("⏳ Обновить время")


class ButtonChooseAnotherTime(ButtonBase):
    text: LazyProxy = _("⏳ Выбрать другое время")


class ButtonCleaning(ButtonBase):
    text: LazyProxy = _("Чистка")


class ButtonApproveRequests(ButtonBase):
    text: LazyProxy = _("Прием заявок")


class ButtonDelay(ButtonBase):
    text: LazyProxy = _("Задержка")


class ButtonMailing(ButtonBase):
    text: LazyProxy = _("Рассылка")


class ButtonCreatives(ButtonBase):
    text: LazyProxy = _("Креативы")


class ButtonContentPlan(ButtonBase):
    text: LazyProxy = _("Контент-план")


class ButtonSettings(ButtonBase):
    text: LazyProxy = _("Настройки")


class ButtonMyBots(ButtonBase):
    text: LazyProxy = _("Мои боты")


class ButtonGreetings(ButtonBase):
    text: LazyProxy = _("Приветствие")


class ButtonPurchase(ButtonBase):
    text: LazyProxy = _("Закуп")


class ButtonRefresh(ButtonBase):
    text: LazyProxy = _("Обновить")


class ButtonCaptcha(ButtonBase):
    text: LazyProxy = _("Капча")


class ButtonChannels(ButtonBase):
    text: LazyProxy = _("Каналы")


class ButtonSubscription(ButtonBase):
    text: LazyProxy = _("Подписка")


class ButtonNotification(ButtonBase):
    text: LazyProxy = _("Уведомления")


class ButtonAnalysis(ButtonBase):
    text: LazyProxy = _("Анализ")


class ButtonKeyboard(ButtonBase):
    text: LazyProxy = _("Клавиатура")


class ButtonTimezone(ButtonBase):
    text: LazyProxy = _("Часовой пояс")


class ButtonGlobalLinkOfficial(ButtonBase):
    text: LazyProxy = _("Глобальные настройки в Nova")


class ButtonSafeModeWithPic(ButtonBase):
    text: LazyProxy = _("Безопасный режим: {pic}")


class ButtonLastMailing(ButtonBase):
    text: LazyProxy = _("Последняя рассылка")


class ButtonLastCleaning(ButtonBase):
    text: LazyProxy = _("Последняя чистка")


class ButtonGeoLang(ButtonBase):
    text: LazyProxy = _("Гео языки")


class ButtonCountGreetings(ButtonBase):
    text: LazyProxy = _("Кол-во приветствий")


class ButtonCountCreatives(ButtonBase):
    text: LazyProxy = _("Кол-во креативов")


class ButtonNotifySubscription(ButtonBase):
    text: LazyProxy = _("🔈 о подписке")


class ButtonNotifyCleaning(ButtonBase):
    text: LazyProxy = _("🔈 о чистке")


class ButtonNotifyPurchase(ButtonBase):
    text: LazyProxy = _("🔈 о конце закупа")


class ButtonStartAnalysis(ButtonBase):
    text: LazyProxy = _("🔎 Начать анализ")


class ButtonStopAnalysis(ButtonBase):
    text: LazyProxy = _("♦️ Остановить анализ")


class ButtonStopMailing(ButtonBase):
    text: LazyProxy = _("♦️ Остановить рассылку")


class ButtonStopCleaning(ButtonBase):
    text: LazyProxy = _("♦️ Остановить чистку")


class ButtonBegin(ButtonBase):
    text: LazyProxy = _("Начать")


class ButtonRegularCleaning(ButtonBase):
    text: LazyProxy = _("Регулярная чистка")


class ButtonCleanInactive(ButtonBase):
    text: LazyProxy = _("Почистить мертвых")


class ButtonClean(ButtonBase):
    text: LazyProxy = _("Почистить")


class ButtonChangeLinks(ButtonBase):
    text: LazyProxy = _("Замена ссылок")


class ButtonChangeText(ButtonBase):
    text: LazyProxy = _("Изменить текст")


class ButtonDetachMedia(ButtonBase):
    text: LazyProxy = _("Открепить медиа")


class ButtonAttachMedia(ButtonBase):
    text: LazyProxy = _("Прикрепить медиа")


class ButtonPreview(ButtonBase):
    text: LazyProxy = _("Превью: {preview}")


class ButtonRemoveDescription(ButtonBase):
    text: LazyProxy = _("Удалить описание")


class ButtonChangeDescription(ButtonBase):
    text: LazyProxy = _("Изменить описание")


class ButtonAddDescription(ButtonBase):
    text: LazyProxy = _("Добавить описание")


class ButtonAddUrlButtons(ButtonBase):
    text: LazyProxy = _("URL-кнопки")


class ButtonRemoveUrlButtons(ButtonBase):
    text: LazyProxy = _("🗑 URL-кнопки")


class ButtonCustomSmileUrlButtons(ButtonBase):
    text: LazyProxy = _("{pic} URL-кнопки")


class ButtonAddReactions(ButtonBase):
    text: LazyProxy = _("Реакции")


class ButtonRemoveReactions(ButtonBase):
    text: LazyProxy = _("🗑 Реакции")


class ButtonCustomSmileReactions(ButtonBase):
    text: LazyProxy = _("{pic} Реакции")


class ButtonCancel(ButtonBase):
    text: LazyProxy = _("❮ Отменить")


class ButtonReady(ButtonBase):
    text: LazyProxy = _("Готово ❯")


class ButtonGlobalCleaning(ButtonBase):
    text: LazyProxy = _("Глобальная")


class ButtonOnlyGreetings(ButtonBase):
    text: LazyProxy = _("Только приветствия")


class ButtonOnlyMailings(ButtonBase):
    text: LazyProxy = _("Только рассылку")


class ButtonChangeLinksText(ButtonBase):
    text: LazyProxy = _("В тексте")


class ButtonChangeLinksButtons(ButtonBase):
    text: LazyProxy = _("В кнопках")


class ButtonChangeLinksAll(ButtonBase):
    text: LazyProxy = _("Заменить все")


class ButtonChangeLinksSelectAll(ButtonBase):
    text: LazyProxy = _("Выбрать все")


class ButtonDeselectAll(ButtonBase):
    text: LazyProxy = _("Снять все")


class ButtonCopy(ButtonBase):
    text: LazyProxy = _("Копировать")


class ButtonEdit(ButtonBase):
    text: LazyProxy = _("Редактировать")


class ButtonDelete(ButtonBase):
    text: LazyProxy = _("Удалить")


class ButtonDeleteChannel(ButtonBase):
    text: LazyProxy = _("Удалить канал")


class ButtonSupport(ButtonBase):
    text: LazyProxy = _("Поддержка")


class ButtonTitle(ButtonBase):
    text: LazyProxy = _("Название")


class ButtonUse(ButtonBase):
    text: LazyProxy = _("Использовать")


class ButtonShare(ButtonBase):
    text: LazyProxy = _("Переслать")


class ButtonForGreeting(ButtonBase):
    text: LazyProxy = _("Для приветствия")


class ButtonForMailing(ButtonBase):
    text: LazyProxy = _("Для рассылки")


class ButtonStatistics(ButtonBase):
    text: LazyProxy = _("Статистика")


class ButtonStatisticsClicks(ButtonBase):
    text: LazyProxy = _("Статистика нажатий")


class ButtonMessage(ButtonBase):
    text: LazyProxy = _("Сообщение")


class ButtonCreate(ButtonBase):
    text: LazyProxy = _("Создать")


class ButtonCreateWithPic(ButtonBase):
    text: LazyProxy = _("Создать ➕")


class ButtonStandardKeyboard(ButtonBase):
    text: LazyProxy = _("Стандарт")


class ButtonBigKeyboard(ButtonBase):
    text: LazyProxy = _("Большая")


class ButtonBeforeGreeting(ButtonBase):
    text: LazyProxy = _("Перед приветствием")


class ButtonOptionalCaptcha(ButtonBase):
    text: LazyProxy = _("По желанию")


class ButtonApply(ButtonBase):
    text: LazyProxy = _("Применить")


class ButtonWithoutDelay(ButtonBase):
    text: LazyProxy = _("Без задержки")


class ButtonLaunch(ButtonBase):
    text: LazyProxy = _("Запустить")


class ButtonLaunchAdmin(ButtonBase):
    text: LazyProxy = _("Запустить админскую")


class ButtonSchedule(ButtonBase):
    text: LazyProxy = _("Запланировать")


class ButtonScheduleAcceptRequests(ButtonBase):
    text: LazyProxy = _("Запланировать прием заявок")


class ButtonApproveAllPendings(ButtonBase):
    text: LazyProxy = _("Принять всех")


class ButtonDeclineAllPendings(ButtonBase):
    text: LazyProxy = _("Отклонить всех")


class ButtonCheckJoined(ButtonBase):
    text: LazyProxy = _("Проверить вступивших")


class ButtonCancelRunningJob(ButtonBase):
    text: LazyProxy = _("🛑 Остановить обработку заявок")


class ButtonTrashResetIndicators(ButtonBase):
    text: LazyProxy = _("Обнулить показатели")


class ButtonResetIndicators(ButtonBase):
    text: LazyProxy = _("❌ Обнулить показатели")


class ButtonAccordingToScheduler(ButtonBase):
    text: LazyProxy = _("По расписанию → {pic}")


class ButtonWithoutCleaning(ButtonBase):
    text: LazyProxy = _("Без чистки")


class ButtonAfterGreeting(ButtonBase):
    text: LazyProxy = _("После{number} приветствия")


class ButtonSpoilerWithPic(ButtonBase):
    text: LazyProxy = _("Спойлер: {pic}")


class ButtonExpandCalendar(ButtonBase):
    text: LazyProxy = _("🗓 Развернуть календарь")


class ButtonCollapseCalendar(ButtonBase):
    text: LazyProxy = _("🗓 Свернуть календарь")


class ButtonApproveSuccesData(ButtonBase):
    text: LazyProxy = _("Да, все верно")


class ButtonChangeDate(ButtonBase):
    text: LazyProxy = _("Изменить дату")


class ButtonChange(ButtonBase):
    text: LazyProxy = _("Изменить")


class ButtonHandleMassiveRequests(ButtonBase):
    text: LazyProxy = _("Массовая обработка заявок")


class ButtonAutoAccept(ButtonBase):
    text: LazyProxy = _("Автоприем")


class ButtonRegularAccept(ButtonBase):
    text: LazyProxy = _("Регулярный прием")
    reply_text: Template = jinja_env.get_template("channel_regular_accept.html")


class ButtonAcceptSettings(ButtonBase):
    text: LazyProxy = _("Настройки приема")


class ButtonTimeTable(ButtonBase):
    text: LazyProxy = _("📆 Расписание")
    reply_text: Template = jinja_env.get_template("channel_time_table.html")


class ButtonEnableTimeTable(ButtonBase):
    text: LazyProxy = _("Включить расписание")


class ButtonDisableTimeTable(ButtonBase):
    text: LazyProxy = _("Отключить расписание")


class ButtonCheck(ButtonBase):
    text: LazyProxy = _("Проверить")


class ButtonDisableChannel(ButtonBase):
    text: LazyProxy = _("Отключить канал")


class ButtonIntervalLPic(ButtonBase):
    text: LazyProxy = _("⏱ Интервал")


class ButtonImport(ButtonBase):
    text: LazyProxy = _("⬇️ Импорт")
    reply_text: Template = jinja_env.get_template("settings_schedule_import.html")


class ButtonExport(ButtonBase):
    text: LazyProxy = _("⬇️ Экспорт")


class ButtonTrashClear(ButtonBase):
    text: LazyProxy = _("🗑 Очистить")


class ButtonAddTime(ButtonBase):
    text: LazyProxy = _("➕ Добавить время")


class ButtonTimeInvalidFormat(ButtonBase):
    text: LazyProxy = _('Неверный формат времени.\n\nВведите время в формате <b>18:01</b> или <b>18 01</b>.')


class ButtonLanguage(ButtonBase):
    text: LazyProxy = _("Выберите язык.")
    ukrainian_lang: LazyProxy = _("Українська")
    english_lang: LazyProxy = _("English")
    russian_lang: LazyProxy = _("Русский")
    after_change_text: LazyProxy = _("После смены языка не забудьте нажать /start во всех остальных ботах!")


class ButtonClose(ButtonBase):
    text: LazyProxy = _("Закрыть")


class ButtonScheduledMailings(ButtonBase):
    text: LazyProxy = _("Все запланированные рассылки")


class ButtonScheduledCleanings(ButtonBase):
    text: LazyProxy = _("Все запланированные чистки")


class ButtonScheduledBulkRequests(ButtonBase):
    text: LazyProxy = _("Все запланированные приемы заявок")


class ButtonTry(ButtonBase):
    text: LazyProxy = _("Попробуйте")


class ButtonTellFriendsURL(ButtonBase):
    text: LazyProxy = _("\nNova — многофункциональный сервис для владельцев и админов Telegram-каналов, "
                        "в котором можно создать надежного бота для постинга и трафик ботов для монетизации аудитории.")


class ButtonTellFriends(ButtonBase):
    text: LazyProxy = _("Рассказать друзьям")


class ButtonAdditionalBranches(ButtonBase):
    text: LazyProxy = _("Дополнительные ветки")


class ButtonAddLink(ButtonBase):
    text: LazyProxy = _("Добавить ссылку")


class ButtonChangeBranchLinks(ButtonBase):
    text: LazyProxy = _("Изменить ссылки")


class ButtonDeleteAllLinks(ButtonBase):
    text: LazyProxy = _("Удалить все ссылки")


class ButtonChangeBranch(ButtonBase):
    text: LazyProxy = _("Изменить ветку")


class ButtonMainBranch(ButtonBase):
    text: LazyProxy = _("Основная ветка")


class ButtonBranch(ButtonBase):
    text: LazyProxy = _("Ветка")


class ButtonDay(ButtonBase):
    text: LazyProxy = _("Сутки")


class ButtonWeek(ButtonBase):
    text: LazyProxy = _("Неделя")


class ButtonMonth(ButtonBase):
    text: LazyProxy = _("Месяц")