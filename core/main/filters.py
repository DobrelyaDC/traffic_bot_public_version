from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from application.services.query.bots.get_bots_by_id import GetAllBotsByUserIdQuery
from core.main.callback_buttons import add_bot_markup
from core.main.message_bank import BaseMessages


async def check_bots(message: Message, state: FSMContext, shared_session: AsyncSession):
    await state.set_state(None)  # await state.clear() in case if we have problem with cache

    bots = await GetAllBotsByUserIdQuery().handle(user_id=message.from_user.id, session=shared_session)

    if len(bots) > 0:
        return True
    else:
        await message.answer(
            text=BaseMessages.offer_add_new_bot.value,
            reply_markup=add_bot_markup()
        )
        return False
