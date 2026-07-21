from functools import wraps
from typing import Any, Callable

import pymongo
from motor.motor_asyncio import (
    AsyncIOMotorClient,
    AsyncIOMotorClientSession,
    AsyncIOMotorCollection,
    AsyncIOMotorDatabase
)
from pymongo import MongoClient, collection, database, ReadPreference
from pymongo.results import UpdateResult, InsertOneResult

from core_settings import settings
from .enums import UsersStateCollection


def _async_exception_handler(func) -> Callable:
    @wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            result = await func(*args, **kwargs)
            return result
        except Exception as e:
            print(f"An error occurred: {e}")
            return None

    return wrapper


def _exception_handler(func) -> Callable:
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            print(f"An error occurred: {e}")
            return None
    return wrapper


class UsersStateRepository:

    def __init__(self, client: AsyncIOMotorClient, session: AsyncIOMotorClientSession):
        self.client = client
        self.session = session
        self.index_name = "core_index"
        self.collection_names = [UsersStateCollection.BOT_REQUESTS.value]
        self.indexes = {
            "auto_action_index": [("auto_action_id", pymongo.ASCENDING)],
            "status_index": [("status", pymongo.ASCENDING)],
            "chat_id_index": [("chat_id", pymongo.ASCENDING)],
            "user_id_index": [("user_id", pymongo.ASCENDING)],
            "bot_id_index": [("bot_id", pymongo.ASCENDING)]
        }
        self.unique_indexes = {
            "internal_id_index": [("internal_id", pymongo.ASCENDING)],
        }

    def get_db(self) -> AsyncIOMotorDatabase:
        return self.client.get_database(settings.MONGO_DB_NAME, read_preference=ReadPreference.SECONDARY_PREFERRED)

    async def get_collection(self, db: AsyncIOMotorDatabase, collection_name: str) -> AsyncIOMotorCollection:
        # disable index
        if collection_name not in self.collection_names:
            collection = db[collection_name]
            await self.generate_indexes(collection=collection)
        else:
            collection = db[collection_name]
        return collection

    async def generate_indexes(self, collection: AsyncIOMotorCollection) -> AsyncIOMotorCollection:
        exists_indexes = await collection.index_information()
        for name, data in self.indexes.items():
            if name not in exists_indexes:
                await collection.create_index(data, name=name)

        for name, data in self.unique_indexes.items():
            if name not in exists_indexes:
                await collection.create_index(data, name=name, unique=True)

    @_async_exception_handler
    async def do_insert(self, collection: AsyncIOMotorCollection, search_data: dict,
                        data: dict) -> AsyncIOMotorCollection:
        return await collection.replace_one(search_data, data, True)

    @_async_exception_handler
    async def do_find_one(self, collection: AsyncIOMotorCollection, data: dict) -> dict:
        return await collection.find_one(data)

    @_async_exception_handler
    async def do_find(self, collection: AsyncIOMotorCollection, data: dict, limit=1000) -> tuple[Any, ...]:
        cursor = collection.find(data)
        cursor.batch_size(100)
        documents = await cursor.to_list(length=limit)
        docs = list()
        while documents:
            docs.extend(documents)
            documents = await cursor.to_list(length=limit)
        return tuple(docs)

    @_async_exception_handler
    async def do_count(self, collection: AsyncIOMotorCollection, data: dict) -> int:
        result = await collection.count_documents(data)
        return result

    @_async_exception_handler
    async def _do_update(self, collection: AsyncIOMotorCollection, id_data: dict,
                         data_to_replace: dict) -> dict | None:
        return await collection.replace_one(id_data, {'$set': data_to_replace})

    @_async_exception_handler
    async def do_update_many(self, collection: AsyncIOMotorCollection, id_data: dict,
                             data_to_replace: dict) -> dict | None:
        return await collection.update_many(id_data, {'$set': data_to_replace})

    @_async_exception_handler
    async def do_update(self, collection: AsyncIOMotorCollection, search_data: dict, update_data: dict) -> dict | None:
        old_document = await self.do_find_one(collection=collection, data=search_data)
        if old_document:
            _id = old_document['_id']
            return await self._do_update(
                collection=collection,
                id_data={'_id': _id},
                data_to_replace=update_data
            )
        return None

    @_async_exception_handler
    async def do_get_and_update_many(self, collection: AsyncIOMotorCollection, search_data: dict,
                                     update_data: dict) -> dict | None:
        old_documents = await self.do_find(collection=collection, data=search_data)
        if old_documents:
            ids = (d['_id'] for d in old_documents)
            return await self.do_update_many(
                collection=collection,
                id_data={'_id': {'$in': ids}},
                data_to_replace=update_data
            )
        return None

    @_async_exception_handler
    async def do_delete_many(self, collection: AsyncIOMotorCollection, search_data: dict) -> bool | None:
        result = await collection.delete_many(
            filter=search_data,
            
        )
        return result

    @_async_exception_handler
    async def do_patch(self, collection: AsyncIOMotorCollection, search_data: dict, update_data: dict) -> dict | None:
        return await collection.update_one(
            search_data,
            {'$set': update_data},
        )

    @_async_exception_handler
    async def do_patch_many(self, collection: AsyncIOMotorCollection, search_data: dict,
                            update_data: dict) -> dict | None:
        return await collection.update_many(
            search_data,
            {'$set': update_data},
        )

    @_async_exception_handler
    async def do_patch_array(self, collection: AsyncIOMotorCollection, search_data: dict,
                             data: dict, operation: str = '$push') -> AsyncIOMotorCollection:
        return await collection.update_many(
            search_data,
            {operation: data}
        )

    def cleaning_pipeline(self, bot_id, with_count: bool = True) -> list:
        query = [
            {
                '$match':
                    {
                        'bot_id': str(bot_id),
                        'is_active': True
                    }
            },
            {
                "$sort": {"user_id": 1, "created_at": 1}
            },
            {
                "$group": {
                    "_id": "$user_id",
                    "doc": {"$first": "$$ROOT"}
                }
            },
            {
                "$replaceRoot": {"newRoot": "$doc"}
            }
        ]
        if with_count:
            query.append(
                {
                    "$count": "distinct_user_ids"
                }
            )
        return query

    def mailing_pipeline(self, bot_id, with_count: bool = True) -> list:
        query = [
            {
                '$match':
                    {
                        'bot_id': str(bot_id),
                        'is_active': True
                    }
            },
            {
                "$sort": {"user_id": 1, "created_at": 1}
            },
            {
                "$group": {
                    "_id": "$user_id",
                    "doc": {"$first": "$$ROOT"}
                }
            },
            {
                "$replaceRoot": {"newRoot": "$doc"}
            }
        ]
        if with_count:
            query.append(
                {
                    "$count": "distinct_user_ids"
                }
            )
        return query

    def admin_mailing_pipeline(self, bot_id, with_count: bool = True) -> list:
        query = [
            {
                '$match':
                    {
                        'bot_id': str(bot_id),
                        'is_active': True,
                        'is_mailing_not_active_user': {'$ne': True}
                    }
            },
            {
                "$sort": {"user_id": 1, "created_at": 1}
            },
            {
                "$group": {
                    "_id": "$user_id",
                    "doc": {"$first": "$$ROOT"}
                }
            },
            {
                "$replaceRoot": {"newRoot": "$doc"}
            }
        ]
        if with_count:
            query.append(
                {
                    "$count": "distinct_user_ids"
                }
            )
        return query

    def analyze_pipeline(self, bot_id, with_count: bool = True) -> list:
        query = [
            {
                "$match": {
                    "bot_id": str(bot_id)
                }
            },
            {
                "$sort": {"user_id": 1, "created_at": 1}
            },
            {
                "$group": {
                    "_id": "$user_id",
                    "doc": {"$first": "$$ROOT"}
                }
            },
            {
                "$replaceRoot": {"newRoot": "$doc"}
            }
        ]
        if with_count:
            query.append(
                {
                    "$count": "distinct_user_ids"
                }
            )
        return query

    def captcha_stats(self, bot_id: str, bot_timezone: str) -> list:
        query = [
            {
                '$match': {
                    'bot_id': str(bot_id),
                    '$expr': {
                        '$gte': [
                            '$created_at',
                            {
                                '$dateFromParts': {
                                    'year': {
                                        '$year': {
                                            'date': '$$NOW',
                                            'timezone': bot_timezone
                                        }
                                    },
                                    'month': {
                                        '$subtract': [
                                            {
                                                '$month': {
                                                    'date': '$$NOW',
                                                    'timezone': bot_timezone
                                                }
                                            },
                                            2
                                        ]
                                    },
                                    'day': 1,
                                    'timezone': bot_timezone
                                }
                            }
                        ]
                    }
                }
            },
            {
                '$facet': {
                    'dailyStats': [
                        {
                            '$sort': {
                                'created_at': -1
                            }
                        },
                        {
                            '$group': {
                                '_id': '$user_id',
                                'created_at': {'$first': '$created_at'},
                                'is_captcha_passed': {'$first': '$is_captcha_passed'}
                            }
                        },
                        {
                            '$addFields': {
                                'date_with_tz': {
                                    '$dateToString': {
                                        'format': '%Y-%m-%d',
                                        'date': '$created_at',
                                        'timezone': bot_timezone
                                    }
                                }
                            }
                        },
                        {
                            '$group': {
                                '_id': '$date_with_tz',
                                'total': {'$sum': 1},
                                'passed': {
                                    '$sum': {
                                        '$cond': [
                                            {'$eq': ['$is_captcha_passed', True]},
                                            1,
                                            0
                                        ]
                                    }
                                }
                            }
                        },
                        {
                            '$sort': {
                                '_id': -1
                            }
                        }
                    ]
                }
            },
            {
                '$project': {
                    'stats': '$dailyStats'
                }
            }
        ]
        return query


class SyncUsersStateRepository:
    def __init__(self, client: MongoClient):
        self.client = client
        self.index_name = "core_index"
        self.collection_names = [UsersStateCollection.BOT_REQUESTS.value]
        self.indexes = {
            "auto_action_index": [("auto_action_id", pymongo.ASCENDING)],
            "status_index": [("status", pymongo.ASCENDING)],
            "chat_id_index": [("chat_id", pymongo.ASCENDING)],
            "user_id_index": [("user_id", pymongo.ASCENDING)],
            "bot_id_index": [("bot_id", pymongo.ASCENDING)]
        }
        self.unique_indexes = {
            "internal_id_index": [("internal_id", pymongo.ASCENDING)],
        }

    def get_db(self) -> database.Database:
        return self.client.get_database(settings.MONGO_DB_NAME, read_preference=ReadPreference.SECONDARY_PREFERRED)

    def get_collection(self, db: database.Database, collection_name: str) -> collection.Collection:
        # disable index
        if collection_name not in self.collection_names:
            collection = db[collection_name]
            self.generate_indexes(collection=collection)
        else:
            collection = db[collection_name]
        return collection

    def generate_indexes(self, collection: collection.Collection):
        exists_indexes = collection.index_information()
        for name, data in self.indexes.items():
            if name not in exists_indexes:
                collection.create_index(data, name=name)

        for name, data in self.unique_indexes.items():
            if name not in exists_indexes:
                collection.create_index(data, name=name, unique=True)

    @_exception_handler
    def do_insert(self, collection: collection.Collection, search_data: dict, data: dict) -> UpdateResult:
        return collection.replace_one(search_data, data, upsert=True)

    @_exception_handler
    def do_raw_insert(self, collection: collection.Collection, data: dict) -> InsertOneResult:
        return collection.insert_one(data)

    @_exception_handler
    def do_find_one(self, collection: collection.Collection, data: dict) -> dict:
        return collection.find_one(data)

    @_exception_handler
    def do_find(self, collection: collection.Collection, data: dict) -> list:
        documents = collection.find(data)
        return list(documents)

    @_exception_handler
    def do_count(self, collection: collection.Collection, data: dict) -> int:
        return collection.count_documents(data)

    @_exception_handler
    def do_update(self, collection: collection.Collection, search_data: dict, update_data: dict):
        doc = collection.find_one(search_data)
        if doc is not None:
            collection.update_one({"_id": doc['_id']}, {"$set": update_data})

    @_exception_handler
    def do_patch(self, collection: collection.Collection, search_data: dict, update_data: dict):
        doc = collection.find_one(search_data)
        if doc is not None:
            collection.update_one({"_id": doc['_id']}, {"$set": update_data})

    @_exception_handler
    def do_patch_many(self, collection: collection.Collection, search_data: dict, update_data: dict):
        collection.update_many(search_data, {"$set": update_data})

    @_exception_handler
    def do_patch_array(self, collection: collection.Collection, search_data: dict, data: dict,
                       operation: str = '$push'):
        collection.update_many(search_data, {operation: data})

    @_exception_handler
    def do_update_many(self, collection: AsyncIOMotorCollection, id_data: dict,
                             data_to_replace: dict) -> dict | None:
        return collection.update_many(id_data, {'$set': data_to_replace})