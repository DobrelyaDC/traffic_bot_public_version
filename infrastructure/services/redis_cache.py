import json
import typing
from contextlib import suppress
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from redis.asyncio.client import Redis as AsyncRedis


class CustomJSONEncoderRedis(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, UUID):
            return str(obj)  # Convert UUID to its string representation
        if isinstance(obj, datetime):
            return obj.isoformat()  # Convert datetime to ISO 8601 format
        return super().default(obj)


class RedisCacheKeys(StrEnum):
    settings = 'chnl:settings:{bot_id}:{channel_id}'
    greeting = 'chnl:greeting:{bot_id}:{channel_id}'
    channel_stats = 'chnl:stat:{bot_id}:{channel_id}'
    user_locale = 'user:locale:{user_id}'
    bot_stats = 'bot:stats:{bot_id}'
    bot_stats_lock = 'bot:stats:{bot_id}:lock'
    bot_settings = 'bot:settings:{bot_id}'
    bot_settings_lock = 'bot:settings:{bot_id}:lock'
    bot_captcha = 'bot:captcha:{bot_id}'
    bot_captcha_stats = 'bot:captcha:stat:{bot_id}'
    user_captcha_msg_id = 'bot:captcha_msg_id:{bot_id}:{user_id}'
    user_captcha_chain_links = 'bot:captcha_chain_links:{bot_id}:{user_id}'
    bot_greetings = 'bot:greetings:{bot_id}'
    bot_active_global_task_state = 'bot:acttask:{bot_id}:{task_id}'
    bot_messages_state = 'bot:messages:{task_id}'
    bot_messages_results = 'bot:messages:{task_id}:results'
    bot_messages_lock = 'bot:messages:{bot_id}:lock'
    bot_messages_captcha_lock = 'bot:messages:{bot_id}:captcha:lock'
    bot_bulk_request_lock = 'bot:bulk_request:{bot_id}:lock'
    bot_bulk_request_analyze_lock = 'bot:bulk_request_analyze:{bot_id}:lock'


class PostingRedisCacheKeys(StrEnum):
    settings = 'chnl:settings:{bot_id}:{channel_id}'
    greeting = 'chnl:greeting:{bot_id}:{channel_id}'
    channel_stats = 'chnl:stat:{bot_id}:{channel_id}'


class StoreRedisCacheKeys(StrEnum):
    settings = 'chnl:settings:{bot_id}:{channel_id}'
    user_locale = 'user:locales:{user_id}'
    bot_stats = 'bot:stats:{bot_id}'
    bot_stats_lock = 'bot:stats:{bot_id}:lock'
    bot_settings = 'bot:settings:{bot_id}'
    bot_active_global_task_state = 'bot:acttask:{bot_id}:{task_id}'
    bot_messages_state = 'bot:messages:{task_id}'
    bot_messages_results = 'bot:messages:{task_id}:results'


class RedisCacheRepository:
    def __init__(self, redis):
        self.redis_client = redis

    async def get(self, key) -> dict:
        data = {}
        try:
            if isinstance(self.redis_client, AsyncRedis):
                value = await self.redis_client.get(key)
            else:
                value = self.redis_client.get(key)
            data = json.loads(value) if value else {}
        except Exception:
            return data
        return data

    async def simple_get(self, key) -> typing.Any:
        try:
            if isinstance(self.redis_client, AsyncRedis):
                value = await self.redis_client.get(key)
            else:
                value = self.redis_client.get(key)
            return value
        except Exception:
            return

    async def set(self, key: str, data, expiration=None, ignore_keys=None, overwrite: bool = False):
        ignore_keys = ignore_keys or ["exists"]
        with suppress(Exception):
            if overwrite:
                current_data = data
            else:
                current_data = await self.get(key)
                if ignore_keys:
                    current_data = {k: v for k, v in current_data.items() if k not in ignore_keys}
                current_data.update(data)

            if isinstance(self.redis_client, AsyncRedis):
                await self.redis_client.set(key, json.dumps(current_data, cls=CustomJSONEncoderRedis), ex=expiration)
            else:
                self.redis_client.set(key, json.dumps(current_data, cls=CustomJSONEncoderRedis), ex=expiration)

    async def simple_set(self, key: str, data, expiration=None):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                await self.redis_client.set(key, data, ex=expiration)
            else:
                self.redis_client.set(key, data, ex=expiration)

    async def lpush(self, key: str, item, expiration=None):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                await self.redis_client.lpush(key, item)
                await self.redis_client.expire(key, expiration)
            else:
                self.redis_client.lpush(key, item)
                self.redis_client.expire(key, expiration)

    async def get_list(self, key):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                list_items = await self.redis_client.lrange(key, 0, -1)
            else:
                list_items = self.redis_client.lrange(key, 0, -1)
            return list_items

    async def clear_list(self, key, len_items):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                current_length = await self.redis_client.llen(key)
                new_length = max(0, current_length - len_items)
                if new_length == 0:
                    await self.redis_client.delete(key)
                else:
                    await self.redis_client.ltrim(key, 0, new_length - 1)
            else:
                current_length = self.redis_client.llen(key)
                new_length = max(0, current_length - len_items)
                if new_length == 0:
                    self.redis_client.delete(key)
                else:
                    self.redis_client.ltrim(key, 0, new_length - 1)

    async def delete(self, key):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                await self.redis_client.delete(key)
            else:
                self.redis_client.delete(key)

    async def hset(self, key: str, items: dict, force_clear: bool = True, expiration=None):
        with suppress(Exception):
            if force_clear:
                await self.delete(key)
            if isinstance(self.redis_client, AsyncRedis):
                await self.redis_client.hset(key, mapping=items)
                if expiration:
                    await self.redis_client.expire(key, expiration)
            else:
                self.redis_client.hset(key, mapping=items)
                if expiration:
                    self.redis_client.expire(key, expiration)

    async def hincrby(self, key: str, nested_key: str, amount: int = 1):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                if await self.redis_client.hexists(key, nested_key):
                    await self.redis_client.hincrby(key, nested_key, amount)
            else:
                if self.redis_client.hexists(key, nested_key):
                    self.redis_client.hincrby(key, nested_key, amount)

    async def get_keys(self, key: str):
        # SCAN instead of KEYS: KEYS is O(N) and blocks the single-threaded
        # server for the whole scan (~10ms/call here), stalling every other
        # client. scan_iter walks the keyspace in cursored batches without
        # blocking. Returns the same list of matching keys.
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                return [k async for k in self.redis_client.scan_iter(match=key, count=500)]
            else:
                return list(self.redis_client.scan_iter(match=key, count=500))

    async def hget_all(self, key) -> dict:
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                return await self.redis_client.hgetall(key)
            else:
                return self.redis_client.hgetall(key)

    async def hget(self, name, key):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                return await self.redis_client.hget(name, key)
            else:
                return self.redis_client.hget(name, key)

    async def hgetall(self, name):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                return await self.redis_client.hgetall(name)
            else:
                return self.redis_client.hgetall(name)

    async def hdel(self, name, key):
        with suppress(Exception):
            if isinstance(self.redis_client, AsyncRedis):
                return await self.redis_client.hdel(name, key)
            else:
                return self.redis_client.hdel(name, key)

    async def delete_for_pattern(self, key_prefix):
        async for key in self.redis_client.scan_iter(key_prefix):
            with suppress(Exception):
                await self.delete(key)

    async def lock(self, key, timeout):
        if isinstance(self.redis_client, AsyncRedis):
            return self.redis_client.lock(key, timeout=timeout, blocking=False)
        else:
            return self.redis_client.lock(key, timeout=timeout, blocking=False)

    def sync_publish(self, channel, data):
        try:
            from core.child.tools import DateTimeEncoder
            return self.redis_client.xadd(channel, {"data": json.dumps(data, cls=DateTimeEncoder)})
        except:
            return

    async def publish(self, channel, data):
        from core.child.tools import DateTimeEncoder
        try:
            if isinstance(self.redis_client, AsyncRedis):
                await self.redis_client.xadd(channel, {"data": json.dumps(data, cls=DateTimeEncoder)})
            else:
                self.sync_publish(channel, data)
            return True
        except Exception:
            return False

    async def incr(self, key_prefix, value: int = 1, expiration: int = None):
        if isinstance(self.redis_client, AsyncRedis):
            r = await self.redis_client.incrby(key_prefix, value)
            if expiration:
                await self.redis_client.expire(key_prefix, expiration)
            return r
        else:
            r = self.redis_client.incrby(key_prefix, value)
            if expiration:
                self.redis_client.expire(key_prefix, expiration)
            return r

    async def decrby(self, key_prefix, value: int = 1):
        if isinstance(self.redis_client, AsyncRedis):
            r = await self.redis_client.decrby(key_prefix, value)
            return r
        else:
            r = self.redis_client.decrby(key_prefix, value)
            return r

    async def get_async_pipeline(self) -> typing.Any:
        if isinstance(self.redis_client, AsyncRedis):
            return await self.redis_client.pipeline(transaction=True)

