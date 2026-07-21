import functools
from dataclasses import asdict

from aiohttp import web
from asgiref.sync import sync_to_async

from core.child.tasks import handle_cryptomus_payment_task, handle_liqpay_payment_task
from infrastructure.services.payments.cryptomus.cryptomus import (
    CryptomusAdapter
)
from infrastructure.services.payments.liqpay.liqpay import (
    LiqPayAdapter
)


async def cryptomus(request):
    data = await request.json()
    adapter = CryptomusAdapter()
    payment_data = await adapter.handle_webhook(data)
    if payment_data is not None:
        pass
        await sync_to_async(
            functools.partial(
                handle_cryptomus_payment_task,
                data=asdict(payment_data)
            )
        )()
    return web.Response(text="Success!")


async def liqpay(request):
    result_data = await request.post()
    data = result_data.get('data')
    signature = result_data.get('signature')
    if data and signature:
        adapter = LiqPayAdapter()
        payment_data = await adapter.handle_webhook(data=data, signature=signature)
        if payment_data is not None:
            await sync_to_async(
                functools.partial(
                    handle_liqpay_payment_task,
                    data=asdict(payment_data)
                )
            )()
    return web.Response(text="Success!")
