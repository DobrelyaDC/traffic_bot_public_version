from aiogram import types

from core.main.tools import wrapper_buttons


def get_captcha_posts_buttons_markup(buttons_url: str) -> list[list[types.KeyboardButton]]:
    list_buttons = wrapper_buttons(buttons_url)
    buttons = []
    for button_text in list_buttons:
        parts = button_text.split(" | ")
        button_instances = []
        for part in parts:
            button_instances.append(types.KeyboardButton(text=part))
        buttons.append(button_instances)

    return buttons

