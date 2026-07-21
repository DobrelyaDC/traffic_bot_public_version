import base64
import hashlib
import json
import typing
from typing import Any

import httpx
from core_settings import settings
from httpx import HTTPStatusError, TimeoutException
from infrastructure.services.payments.base import PaymentAdapterAbstract
from infrastructure.services.payments.cryptomus.dto import \
    WebhookData as CryptomusWebhookData


class CryptomusAdapter(PaymentAdapterAbstract):
    BASE_URL = "https://api.cryptomus.com/v1"
    TEST_WEBHOOK_BASE_URL = "https://api.cryptomus.com/v1/test-webhook/payment"
    MERCHANT = settings.CRYPTOMUS_MERCHANT_ID
    API_KEY = settings.CRYPTOMUS_API_KEY

    def build_headers(self, data=None) -> dict:
        json_dumps = json.dumps(data or '')
        sign = hashlib.md5(
            base64.b64encode(json_dumps.encode('ascii')) + self.API_KEY.encode('ascii')
        ).hexdigest()
        headers = {
            "merchant": self.MERCHANT,
            "sign": sign,
            "Content-Type": "applicaiton/json"
        }
        return headers

    async def create_payment_link(
        self,
        amount: str,
        order_id: str,
        url_return: str,
        url_success: str,
        currency: typing.Optional[str] = None,
        discount_percent: int = 0,
        **kwargs
    ) -> Any:
        data = {
            "amount": amount,
            "currency": currency or 'UAH',
            "order_id": order_id,
            "url_return": url_return,
            "url_success": url_success,
            "url_callback": settings.CRYPTOMUS_URL_WEBHOOK,
            "subtract": 100,
            "accuracy_payment_percent": 2,
            "discount_percent": discount_percent,
        }

        headers = self.build_headers(
            data
        )

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(f"{self.BASE_URL}/payment", headers=headers, json=data)
                response.raise_for_status()
        except HTTPStatusError as http_err:
            print(f"HTTP error occurred: {http_err}")
        except TimeoutException as timeout_err:
            print(f"Request timed out: {timeout_err}")
        except Exception as err:
            print(f"An unexpected error occurred: {err}")
        else:
            result = response.json().get("result", {})
            cryptomus_payment_link = ""
            if result is not None:
                cryptomus_payment_link = result.get("url", "")
            return cryptomus_payment_link

    async def handle_webhook(self, data: dict, **kwargs) -> Any:
        try:
            from_address = data.pop('from', None)
            attrs = {attr: data[attr] for attr in dir(CryptomusWebhookData) if
                     not attr.startswith('__') and attr in data}
            payment_data = CryptomusWebhookData(from_address=from_address, **attrs)
            if payment_data.is_success() or payment_data.is_failed():
                return payment_data
        except Exception as e:
            print(f"Failed handle {e} cryptomus for {data}")

    async def test_webhook(self, data: dict) -> Any:
        """{
            "currency": "UAH",
            "url_callback": "https://your.site/callback",
            "order_id": "our-system-uuid"
            "network": "tron",
            "status": "paid"
        }
        """
        data["url_callback"] = settings.CRYPTOMUS_URL_WEBHOOK
        headers = self.build_headers(
            data
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(self.TEST_WEBHOOK_BASE_URL, headers=headers, json=data)
            print(r)
