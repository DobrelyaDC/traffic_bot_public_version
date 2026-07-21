import asyncio
import datetime
import typing
from dataclasses import asdict
from zoneinfo import ZoneInfo

from motor.motor_asyncio import AsyncIOMotorClientSession

from application.services.query.bots.get_bot_settings import GetBotSettingsByIdQuery
from application.services.query.bots.get_bots_by_id import GetBotByTokenQuery
from core.child.tools import get_redis_connection_storage, build_sql_all_sessions
from core_settings import settings
from domain.users_state.enums import UsersStateCollection
from domain.users_state.models import UserStatsResult
from domain.users_state.repositories import UsersStateRepository
from infrastructure.services.redis_cache import RedisCacheKeys, RedisCacheRepository


async def get_pipeline(unique_bot_id, tz):
    date = datetime.datetime.now(tz=ZoneInfo(str(tz)))
    date = date.replace(hour=0, minute=0, second=0, microsecond=0)
    plus_one = (date + datetime.timedelta(days=1)).astimezone(ZoneInfo('UTC'))
    minus_one = (date - datetime.timedelta(days=1)).astimezone(ZoneInfo('UTC'))
    minus_seven = (date - datetime.timedelta(days=7)).astimezone(ZoneInfo('UTC'))
    utc_date = date.astimezone(ZoneInfo('UTC'))

    pipeline = [
        {
            '$match': {
                'bot_id': str(unique_bot_id)
            }
        },
        {
            '$facet': {
                'basicMetrics': [
                    {
                        "$group": {
                            "_id": "$user_id",
                            "language_code": {"$first": "$user_data.language_code"},
                            "is_active": {"$first": "$is_active"},
                            "created_at": {"$first": "$created_at"}
                        }
                    },
                    {
                        '$addFields': {
                            'is_today': {
                                '$cond': [
                                    {
                                        '$and': [
                                            {'$gte': ['$created_at', utc_date]},
                                            {'$lt': ['$created_at', plus_one]}
                                        ]
                                    }, 1, 0]
                            },
                            'is_yesterday': {
                                '$cond': [
                                    {
                                        '$and': [
                                            {'$gte': ['$created_at', minus_one]},
                                            {'$lt': ['$created_at', utc_date]}
                                        ]
                                    }, 1, 0]
                            },
                            'is_this_week': {
                                '$cond': [
                                    {
                                        '$and': [
                                            {'$gte': ['$created_at', minus_seven]},
                                            {'$lt': ['$created_at', plus_one]}
                                        ]
                                    }, 1, 0]
                            }
                        }
                    },
                    {
                        '$group': {
                            '_id': None,
                            'all_users': {'$sum': 1},
                            'active_users': {
                                '$sum': {'$cond': [{'$eq': ['$is_active', True]}, 1, 0]}
                            },
                            'inactive_users': {
                                '$sum': {'$cond': [{'$eq': ['$is_active', False]}, 1, 0]}
                            },
                            'ua_users': {
                                '$sum': {'$cond': [{'$eq': ['$language_code', 'uk']}, 1, 0]}
                            },
                            'ru_users': {
                                '$sum': {'$cond': [{'$eq': ['$language_code', 'ru']}, 1, 0]}
                            },
                            'en_users': {
                                '$sum': {'$cond': [{'$eq': ['$language_code', 'en']}, 1, 0]}
                            },
                            'other_users': {
                                '$sum': {
                                    '$cond': [
                                        {'$not': [{'$in': ['$language_code', ['uk', 'ru', 'en']]}]},
                                        1,
                                        0
                                    ]
                                }
                            },
                            'today_users': {'$sum': '$is_today'},
                            'yesterday_users': {'$sum': '$is_yesterday'},
                            'week_users': {'$sum': '$is_this_week'}
                        }
                    }
                ]
            }
        },
        {
            '$project': {
                'result': {
                    '$mergeObjects': [
                        {'$arrayElemAt': ['$basicMetrics', 0]},
                        {
                            'percent_active_users': {
                                '$round': [
                                    {
                                        '$multiply': [
                                            {
                                                '$divide': [
                                                    {'$arrayElemAt': ['$basicMetrics.active_users', 0]},
                                                    {'$arrayElemAt': ['$basicMetrics.all_users', 0]}
                                                ]
                                            },
                                            100
                                        ]
                                    },
                                    1
                                ]
                            },
                            'percent_inactive_users': {
                                '$round': [
                                    {
                                        '$multiply': [
                                            {
                                                '$divide': [
                                                    {'$arrayElemAt': ['$basicMetrics.inactive_users', 0]},
                                                    {'$arrayElemAt': ['$basicMetrics.all_users', 0]}
                                                ]
                                            },
                                            100
                                        ]
                                    },
                                    1
                                ]
                            },
                            'percent_ua_users': {
                                '$round': [
                                    {
                                        '$multiply': [
                                            {
                                                '$divide': [
                                                    {'$arrayElemAt': ['$basicMetrics.ua_users', 0]},
                                                    {'$arrayElemAt': ['$basicMetrics.all_users', 0]}
                                                ]
                                            },
                                            100
                                        ]
                                    },
                                    1
                                ]
                            },
                            'percent_ru_users': {
                                '$round': [
                                    {
                                        '$multiply': [
                                            {
                                                '$divide': [
                                                    {'$arrayElemAt': ['$basicMetrics.ru_users', 0]},
                                                    {'$arrayElemAt': ['$basicMetrics.all_users', 0]}
                                                ]
                                            },
                                            100
                                        ]
                                    },
                                    1
                                ]
                            },
                            'percent_en_users': {
                                '$round': [
                                    {
                                        '$multiply': [
                                            {
                                                '$divide': [
                                                    {'$arrayElemAt': ['$basicMetrics.en_users', 0]},
                                                    {'$arrayElemAt': ['$basicMetrics.all_users', 0]}
                                                ]
                                            },
                                            100
                                        ]
                                    },
                                    1
                                ]
                            },
                            'percent_other_users': {
                                '$round': [
                                    {
                                        '$multiply': [
                                            {
                                                '$divide': [
                                                    {'$arrayElemAt': ['$basicMetrics.other_users', 0]},
                                                    {'$arrayElemAt': ['$basicMetrics.all_users', 0]}
                                                ]
                                            },
                                            100
                                        ]
                                    },
                                    1
                                ]
                            }
                        }
                    ]
                }
            }
        },
        {
            '$replaceRoot': {
                'newRoot': '$result'
            }
        }
    ]
    return pipeline


async def aggregate_stats(unique_bot_id, collection, redis_storage, bots_map, bot_settings_bank, semaphore):
    try:
        async with semaphore:
            if bots_map:
                bot = bots_map.get(unique_bot_id)
                if bot:
                    bot_settings = bot_settings_bank.get(str(bot.id))
                    if bot_settings:
                        tz = bot_settings.timezone
                        pipeline = await get_pipeline(
                            unique_bot_id,
                            tz
                        )
                        results = await collection.aggregate(pipeline).to_list(length=None)
                        result_dict = next(iter(results), {})
                        result = UserStatsResult(
                            all_users=UserStatsResult.format_users(str(result_dict.get('all_users', 0) or 0)),
                            active_users=UserStatsResult.format_users(str(result_dict.get('active_users', 0) or 0)),
                            percent_active_users=str(result_dict.get('percent_active_users', 0) or 0),
                            inactive_users=UserStatsResult.format_users(str(result_dict.get('inactive_users', 0) or 0)),
                            percent_inactive_users=str(result_dict.get('percent_inactive_users', 0) or 0),
                            today_users=UserStatsResult.format_users(str(result_dict.get('today_users', 0) or 0)),
                            yesterday_users=UserStatsResult.format_users(str(result_dict.get('yesterday_users', 0) or 0)),
                            week_users=UserStatsResult.format_users(str(result_dict.get('week_users', 0) or 0)),
                            ua_users=UserStatsResult.format_users(str(result_dict.get('ua_users', 0) or 0)),
                            percent_ua_users=str(result_dict.get('percent_ua_users', 0) or 0),
                            ru_users=UserStatsResult.format_users(str(result_dict.get('ru_users', 0) or 0)),
                            percent_ru_users=str(result_dict.get('percent_ru_users', 0) or 0),
                            en_users=UserStatsResult.format_users(str(result_dict.get('en_users', 0) or 0)),
                            percent_en_users=str(result_dict.get('percent_en_users', 0) or 0),
                            other_users=UserStatsResult.format_users(str(result_dict.get('other_users', 0) or 0)),
                            percent_other_users=str(result_dict.get('percent_other_users', 0) or 0),
                        )
                        key = RedisCacheKeys.bot_stats.format(
                            bot_id=unique_bot_id
                        )
                        bot_stats = asdict(result)
                        await redis_storage.set(
                            key,
                            {"bot_stats": bot_stats},
                            expiration=None
                        )
    except Exception as e:
        print(f"Failed collect stats for {unique_bot_id} with {e}")


async def collect_bot_stats():
    from shared_globals import mongo_engine
    base_storage, redis_storage = get_redis_connection_storage()
    async with await mongo_engine.start_session() as session:
        mongo_repo = UsersStateRepository(client=session.client, session=session)
        db = mongo_repo.get_db()
        collection = await mongo_repo.get_collection(
            db=db,
            collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
        )
        distinct_bot_ids = await collection.distinct("bot_id")
        sessionmaker, shared_sessionmaker = build_sql_all_sessions()
        async with (sessionmaker() as session, shared_sessionmaker() as shared_session):
            bots = await GetBotByTokenQuery().handle_for_unique_ids(
                unique_bot_ids=[str(i) for i in distinct_bot_ids],
                session=shared_session
            )
            bots_map = {str(bot.unique_bot_id): bot for bot in bots}
            bot_settings = await GetBotSettingsByIdQuery(None).get_all_by_ids(
                ids_=list(str(bot.id) for bot in bots),
                session=session
            )
            bot_settings_bank = {str(bot_setting.bot_id): bot_setting for bot_setting in bot_settings}
        concurrency_limit = 10
        semaphore = asyncio.Semaphore(concurrency_limit)
        tasks = [aggregate_stats(bot_id, collection, redis_storage, bots_map, bot_settings_bank, semaphore) for bot_id
                 in distinct_bot_ids]
        await asyncio.gather(*tasks)
        del tasks[:], distinct_bot_ids


async def collect_bot_stats_specific(unique_bot_id, mongo_session, tz):
    user_stats_repo = UsersStateRepository(client=mongo_session.client, session=mongo_session)
    db = user_stats_repo.get_db()
    collection = await user_stats_repo.get_collection(
        db=db,
        collection_name=str(UsersStateCollection.BOT_REQUESTS.value)
    )
    pipeline = await get_pipeline(
        unique_bot_id,
        tz
    )
    results = await collection.aggregate(pipeline).to_list(length=None)
    result_dict = next(iter(results), {})
    result = UserStatsResult(
        all_users=UserStatsResult.format_users(str(result_dict.get('all_users', 0) or 0)),
        active_users=UserStatsResult.format_users(str(result_dict.get('active_users', 0) or 0)),
        percent_active_users=str(result_dict.get('percent_active_users', 0) or 0),
        inactive_users=UserStatsResult.format_users(str(result_dict.get('inactive_users', 0) or 0)),
        percent_inactive_users=str(result_dict.get('percent_inactive_users', 0) or 0),
        today_users=UserStatsResult.format_users(str(result_dict.get('today_users', 0) or 0)),
        yesterday_users=UserStatsResult.format_users(str(result_dict.get('yesterday_users', 0) or 0)),
        week_users=UserStatsResult.format_users(str(result_dict.get('week_users', 0) or 0)),
        ua_users=UserStatsResult.format_users(str(result_dict.get('ua_users', 0) or 0)),
        percent_ua_users=str(result_dict.get('percent_ua_users', 0) or 0),
        ru_users=UserStatsResult.format_users(str(result_dict.get('ru_users', 0) or 0)),
        percent_ru_users=str(result_dict.get('percent_ru_users', 0) or 0),
        en_users=UserStatsResult.format_users(str(result_dict.get('en_users', 0) or 0)),
        percent_en_users=str(result_dict.get('percent_en_users', 0) or 0),
        other_users=UserStatsResult.format_users(str(result_dict.get('other_users', 0) or 0)),
        percent_other_users=str(result_dict.get('percent_other_users', 0) or 0),
    )
    return result


async def collect_bot_stats_with_cache(
    unique_bot_id: str,
    mongo_session: AsyncIOMotorClientSession,
    redis_storage: RedisCacheRepository,
    tz=settings.DEFAULT_TIMEZONE,
    with_clear: bool = False
) -> dict:
    try:
        key = RedisCacheKeys.bot_stats.format(
            bot_id=unique_bot_id
        )
        lock_key = RedisCacheKeys.bot_stats_lock.format(
            bot_id=unique_bot_id
        )
        current: typing.Optional[dict] = await redis_storage.get(key)
        if with_clear:
            lock_key_exists = await redis_storage.simple_get(lock_key)
            if not lock_key_exists:
                print(f"Collect bot stats with clear for {unique_bot_id}")
                current: typing.Optional[dict] = None
                await redis_storage.simple_set(lock_key, 1, expiration=10)

        if current is None or current == {}:
            bot_stats = await collect_bot_stats_specific(
                unique_bot_id=unique_bot_id,
                mongo_session=mongo_session,
                tz=tz
            )
            bot_stats = asdict(bot_stats)
            await redis_storage.set(
                key,
                {"bot_stats": bot_stats},
                expiration=None
            )
            return bot_stats
        if not isinstance(current, dict):
            return asdict(UserStatsResult())
        return current.get("bot_stats", asdict(UserStatsResult()))
    except Exception as e:
        print(f"Failed bot stats for {unique_bot_id} with {e}")
        return asdict(UserStatsResult())


async def clear_bot_stats_from_cache(redis_storage: RedisCacheRepository, bot_unique_bot_id: str, deleted_count: int):
    key = RedisCacheKeys.bot_stats.format(
        bot_id=bot_unique_bot_id
    )
    current: typing.Optional[dict] = await redis_storage.get(key)
    if current is not None and current != {}:
        try:
            inactive_users = int(current.get("inactive_users", 0))
        except:
            inactive_users = 0
        try:
            all_users = int(current.get("all_users", 0))
        except:
            all_users = 0
        if inactive_users > 0 and all_users > 0:
            inactive_users = inactive_users - deleted_count
            all_users = all_users - deleted_count
            if inactive_users <= 0:
                inactive_users = 0
            current["inactive_users"] = str(inactive_users)
            if all_users <= 0:
                all_users = 0
            current["all_users"] = str(all_users)
            key = RedisCacheKeys.bot_stats.format(
                bot_id=bot_unique_bot_id
            )
            await redis_storage.set(
                key,
                {"bot_stats": current},
                expiration=None
            )
