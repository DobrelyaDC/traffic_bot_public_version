import asyncio
import os
import signal
import uuid
from argparse import ArgumentParser

import psutil
import ujson as json
import uvloop
from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession

from core.child.retry_handlers import retry_collect_stat_action_with_timeout
from core.child.tasks import bot_message_action_task_async, async_bulk_request_join_task, \
    async_captcha_update_user_state_task, async_left_or_joined_update_in_data_store_task, \
    async_handle_captcha_actions_base_user_request_send_messages_handler, \
    async_handle_captcha_actions_user_request_state_handler, async_request_update_in_data_store_task, \
    async_clear_user_msg_ids_from_mongo_task, async_bot_delete_message_task_prepare, \
    async_update_user_state_for_channel_in_data_store_task, async_update_user_state_in_data_store_task
from core_settings import settings
from shared_globals import base_storage

parser = ArgumentParser("Worker")
parser.add_argument("-rt", "--run-type", type=str, nargs='+', default=["messages"])
parser.add_argument("-m", "--memory", type=str, default="2000")
parser.add_argument("-tm", "--total-messages", type=str, default="15000")
args = parser.parse_args()

RUN_TYPES: list = args.run_type if isinstance(args.run_type, list) else [args.run_type]
CONSUMER_ID: str = str(uuid.uuid4())
MEMORY_ALLOWED: int = int(args.memory)
TOTAL_MESSAGES: int = int(args.total_messages)
MESSAGES_PROCESSED_COUNT = 0
STOP = False
FORCE_STOP = False
BOTS = dict()
running_tasks = set()
GLOBAL_LOCK = asyncio.Semaphore(1000)

CHANNELS = {
    'messages': settings.MESSAGES_CHANNEL,
    'bulk_request': settings.BULK_REQUESTS_CHANNEL,
    'actions': settings.ACTIONS_CHANNEL,
    'bulk_request_analyze': settings.BULK_REQUESTS_ANALYZE_CHANNEL
}


def get_memory_usage():
    pid = os.getpid()
    py = psutil.Process(pid)
    memory_info = py.memory_info()
    return memory_info.rss / (1024 * 1024)


def is_memory_usage_high():
    global FORCE_STOP
    threshold_mb = MEMORY_ALLOWED
    # Check if threshold_mb is valid
    if not (isinstance(threshold_mb, int) or isinstance(threshold_mb, float)):
        raise ValueError('Threshold must be a number.')
    if threshold_mb <= 0:
        raise ValueError('Threshold must be greater than 0.')
    used_memory = get_memory_usage()
    if not FORCE_STOP and used_memory >= threshold_mb:
        FORCE_STOP = True
        os.kill(os.getpid(), signal.SIGTERM)
    return used_memory >= threshold_mb


async def messages_process(session, kwargs, bots_map):
    try:
        if kwargs.get("bot_id"):
            bot_id = kwargs.pop("bot_id")
            bot_token = kwargs.pop("bot_token")

            if bot_token not in bots_map:
                bots_map[bot_token] = Bot(token=bot_token, session=session)
            bot = bots_map[bot_token]

            user_state = kwargs.pop("user_state")
            handler = kwargs.pop("handler")
            await bot_message_action_task_async(
                bot_id=bot_id,
                bot_token=bot_token,
                bot=bot,
                user_state=user_state,
                handler=handler,
                **kwargs
            )
    except Exception as e:
        print(f"Failed with {e}")


async def bulk_request_process(session, kwargs, bots_map):
    try:
        func_map = {
            'async_bulk_request_join_task': async_bulk_request_join_task
        }
        if kwargs.get("bot_id"):
            bot_id = kwargs.pop("bot_id")
            bot_token = kwargs.pop("bot_token")
            chat_id = kwargs.pop("chat_id")
            user_state = kwargs.pop("user_state")
            action = kwargs.pop("action")
            function_name = kwargs.pop("function_name")
            set_auto_action_id = kwargs.pop("set_auto_action_id", False)
            func = func_map.get(function_name)

            if bot_token not in bots_map:
                bots_map[bot_token] = Bot(token=bot_token, session=session)
            bot = bots_map[bot_token]

            await func(
                chat_id=chat_id,
                user_state=user_state,
                bot_token=bot_token,
                bot_id=bot_id,
                bot=bot,
                action=action,
                set_auto_action_id=set_auto_action_id,
                **kwargs
            )
    except Exception as e:
        print(f"Failed with {e}")


async def actions_process(session, kwargs, bots_map):
    try:
        func_map = {
            'async_captcha_update_user_state_task': async_captcha_update_user_state_task,
            'async_left_or_joined_update_in_data_store_task': async_left_or_joined_update_in_data_store_task,
            'async_handle_captcha_actions_base_user_request_send_messages_handler': async_handle_captcha_actions_base_user_request_send_messages_handler,
            'async_handle_captcha_actions_user_request_state_handler': async_handle_captcha_actions_user_request_state_handler,
            'async_request_update_in_data_store_task': async_request_update_in_data_store_task,
            'async_clear_user_msg_ids_from_mongo_task': async_clear_user_msg_ids_from_mongo_task,
            'async_bot_delete_message_task_prepare': async_bot_delete_message_task_prepare,
            'async_update_user_state_for_channel_in_data_store_task': async_update_user_state_for_channel_in_data_store_task,
            'async_update_user_state_in_data_store_task': async_update_user_state_in_data_store_task
        }
        function_name = kwargs.pop("function_name")
        func = func_map.get(function_name)
        async with GLOBAL_LOCK:
            if func is not None:
                await func(**kwargs)
                await asyncio.sleep(0)
    except Exception as e:
        print(f"Failed with {e}")


async def bulk_request_process_analyze(session, kwargs, bots_map):
    try:
        if kwargs.get("bot_id"):
            bot_id = kwargs.pop("bot_id")
            bot_token = kwargs.pop("bot_token")
            user_state = kwargs.pop("user_state")
            timeout_seconds = kwargs.pop("timeout_seconds")
            task_id = kwargs.pop("task_id", None)

            if bot_token not in bots_map:
                bots_map[bot_token] = Bot(token=bot_token, session=session)
            bot = bots_map[bot_token]

            await retry_collect_stat_action_with_timeout(
                task_id=task_id, bot_id=bot_id, bot_token=bot_token, bot=bot,
                user_state=user_state, timeout_seconds=timeout_seconds
            )
    except Exception as e:
        print(f"Failed with {e}")


async def log_current_active_tasks():
    global MESSAGES_PROCESSED_COUNT, BOTS
    while True:
        print(f"Current active tasks: {MESSAGES_PROCESSED_COUNT}")
        print(f"Current active bots: {len(BOTS.keys())}")
        await asyncio.sleep(15)


async def handle_task(task: asyncio.Task):
    global MESSAGES_PROCESSED_COUNT
    MESSAGES_PROCESSED_COUNT += 1
    try:
        await task
    except Exception:
        pass
    finally:
        MESSAGES_PROCESSED_COUNT -= 1
        if MESSAGES_PROCESSED_COUNT < 0:
            MESSAGES_PROCESSED_COUNT = 0


async def work(run_type, func_callback):
    global MESSAGES_PROCESSED_COUNT, STOP, BOTS
    MESSAGES_PROCESSED_COUNT = 0
    redis = base_storage
    consumer_group = f"{run_type}_group"
    consumer = f"{run_type}_{CONSUMER_ID}"
    # asyncio.create_task(push_metrics(consumer_group, consumer))
    asyncio.create_task(log_current_active_tasks())
    session = AiohttpSession()

    try:
        await redis.xgroup_create(name=CHANNELS[run_type], groupname=consumer_group, id=0,
                                  mkstream=True)
    except Exception as e:
        print(f"raised: {e}")
    try:
        while True:
            if STOP:
                print("Received stop signal")
                await asyncio.sleep(60)
                continue

            if is_memory_usage_high() or MESSAGES_PROCESSED_COUNT > TOTAL_MESSAGES:
                await asyncio.sleep(5)
                continue
            else:
                try:
                    # Read messages from the stream
                    messages = await redis.xreadgroup(
                        groupname=consumer_group,
                        consumername=consumer,
                        streams={CHANNELS[run_type]: '>'},
                        count=150,
                        block=100,
                        noack=True
                    )
                    if messages:
                        message_ids = []
                        for message_list in messages:
                            for message_data in message_list[1]:
                                message_ids.append(message_data[0])
                                data = json.loads(message_data[1].get('data', ''))
                                task = asyncio.create_task(
                                    handle_task(
                                        func_callback(
                                            session,
                                            data,
                                            BOTS
                                        )
                                    )
                                )
                                running_tasks.add(task)
                                task.add_done_callback(running_tasks.discard)
                                del data, message_data
                                await asyncio.sleep(0)

                        if message_ids:
                            await redis.xdel(CHANNELS[run_type], *message_ids)
                            del message_ids[:]
                        del messages[:]
                    del messages
                except Exception as e:
                    # Handle any Redis errors
                    print(f"Redis Error: {e}")
                    await asyncio.sleep(1)
    finally:
        await redis.aclose()
        for bot in BOTS.values():
            await bot.session.close()


async def shutdown():
    global MESSAGES_PROCESSED_COUNT, STOP
    STOP = True
    while MESSAGES_PROCESSED_COUNT > 0:
        print(f"Wait to shutdown current value: {MESSAGES_PROCESSED_COUNT}")
        await asyncio.sleep(1)
    exit()


def handle_sigterm(signum, frame):
    loop = asyncio.get_event_loop()
    loop.create_task(shutdown())


FUNC_CALLBACK = {
    'messages': messages_process,
    'bulk_request': bulk_request_process,
    'actions': actions_process,
    'bulk_request_analyze': bulk_request_process_analyze,
}

if __name__ == "__main__":
    uvloop.install()
    signal.signal(signal.SIGTERM, handle_sigterm)
    signal.signal(signal.SIGINT, handle_sigterm)
    signal.signal(signal.SIGHUP, handle_sigterm)
    signal.signal(signal.SIGQUIT, handle_sigterm)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    coroutines = []
    for rt in RUN_TYPES:
        if rt in FUNC_CALLBACK:
            print(f"Start worker for {rt}")
            coroutines.append(work(rt, FUNC_CALLBACK[rt]))
        else:
            print(f"Unknown run type: {rt}")

    if coroutines:
        loop.run_until_complete(asyncio.gather(*coroutines))
