import typing
from typing import Any

from liqpay.liqpay3 import LiqPay

from core_settings import settings
from infrastructure.services.payments.base import PaymentAdapterAbstract
from .dto import WebhookData


class LiqPayAdapter(PaymentAdapterAbstract):
    LIQPAY_PUBLIC = settings.LIQPAY_PUBLIC
    LIQPAY_SECRET = settings.LIQPAY_SECRET

    async def create_payment_link(
        self,
        amount: str | int | float,
        order_id: str,
        url_return: str,
        url_success: str,
        description: str,
        currency: typing.Optional[str] = None,
        discount_percent: int = 0,
        delivery_emails: typing.List[str] = None,
        language: str = "uk",
        **kwargs
    ) -> Any:
        liqpay = LiqPay(self.LIQPAY_PUBLIC, self.LIQPAY_SECRET)
        data = {
            "amount": amount,
            "currency": currency or 'UAH',
            "order_id": order_id,
            "action": "pay",
            "description": description,
            "language": language,
            "result_url": url_return,
            "server_url": settings.LIQPAY_URL_WEBHOOK,
            "rro_info": {
                "delivery_emails": delivery_emails or []
            }
        }
        return liqpay.checkout_url(data)

    async def handle_webhook(self, data: dict, **kwargs) -> typing.Optional[WebhookData]:
        signature = kwargs.get('signature')
        liqpay = LiqPay(self.LIQPAY_PUBLIC, self.LIQPAY_SECRET)
        sign = liqpay.str_to_sign(self.LIQPAY_SECRET + data + self.LIQPAY_SECRET)
        if sign != signature:
            return None
        response = liqpay.decode_data_from_str(data)
        attrs = {attr: response[attr] for attr in dir(WebhookData) if not attr.startswith('__') and attr in response}
        payment_data = WebhookData(**attrs)
        if payment_data.is_success() or payment_data.is_failed():
            return payment_data
        return None

    async def test_webhook(self, data: dict):
        pass
