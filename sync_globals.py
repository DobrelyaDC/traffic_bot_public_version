import certifi

from core_settings import settings
from pymongo import MongoClient

__all__ = (
    'sync_mongo_engine',
)
sync_mongo_engine = MongoClient(
    settings.MONGO_DB_URL,
    tlsCAFile=certifi.where(),
    serverSelectionTimeoutMS=180000,
    maxPoolSize=300
)
