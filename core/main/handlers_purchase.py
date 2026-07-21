from aiogram import Router, F
from aiogram.types import CallbackQuery, Message

from core.main.callback_buttons import back_to_markup
from core.main.message_bank import BaseMessages

router = Router(name="router_purchase")


@router.callback_query(F.data == "main_purchase_window")
async def callback_main_purchase_window(call: CallbackQuery):
    await call.answer(
        text=BaseMessages.in_developing.value,
        show_alert=True
    )


async def message_main_purchase_window(message: Message):
    await message.answer(
        text=BaseMessages.in_developing.value,
        reply_markup=back_to_markup("main_menu")
    )