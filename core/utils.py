from application.services.query.users.get_user import GetUserByUserIdQuery
from core_settings import settings


async def partners_pre_build(message, session):
    user = await GetUserByUserIdQuery().handle(
        user_id=str(message.from_user.id),
        session=session
    )
    balance = 0
    total_referral_users = 0
    total_collected_from_referrals = 0
    referral_percent = user.referral_percent if user.referral_percent else 50
    ref_link = f"https://t.me/{settings.OFFICIAL_BOT_USERNAME}?start={message.from_user.id}"
    if user:
        balance = user.balance or 0
        total_referral_users = user.total_referral_users or 0
        total_collected_from_referrals = user.total_collected_from_referrals or 0

    return (
        balance,
        total_referral_users,
        total_collected_from_referrals,
        referral_percent,
        ref_link,
        settings.OFFICIAL_BOT_USERNAME
    )
