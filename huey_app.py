import asyncio
import threading

from huey import RedisHuey

from core_settings import settings


huey_app = RedisHuey("traffic-pro-app", url=settings.REDIS_DSN)
huey_greenlet_app = RedisHuey("traffic-pro-tasks", url=settings.REDIS_DSN)
periodic_huey = RedisHuey("traffic-pro-periodic", url=settings.REDIS_DSN)

import core.child.tasks  # noqa

_loop = asyncio.new_event_loop()

_thr = threading.Thread(target=_loop.run_forever, name="Async Runner",
                        daemon=True)
_lock = threading.Lock()


@huey_app.on_startup()
def init_thread():
    with _lock:
        if not _thr.is_alive():
            _thr.start()


def run_async(coro):
    future = asyncio.run_coroutine_threadsafe(coro, _loop)
    return future.result()

