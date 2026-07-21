from typing import Optional

from aiogram import types


def ikb(
        text: str,
        callback_data: Optional[str] = None,
        url: Optional[str] = None,
) -> types.InlineKeyboardButton:
    """Shorthand for a single ``InlineKeyboardButton``.

    Pass ``url`` for a link button, otherwise ``callback_data`` is used.
    """
    if url is not None:
        return types.InlineKeyboardButton(text=text, url=url)
    return types.InlineKeyboardButton(text=text, callback_data=callback_data)


def btn(
        button,
        callback_data: Optional[str] = None,
        url: Optional[str] = None,
) -> types.InlineKeyboardButton:
    """Like :func:`ikb`, but reads the (localized) caption from a ``Button*`` class."""
    return ikb(button.text.value, callback_data=callback_data, url=url)
