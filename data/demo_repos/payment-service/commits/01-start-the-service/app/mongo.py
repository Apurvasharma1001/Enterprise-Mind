from functools import lru_cache

from pymongo import MongoClient
from pymongo.database import Database

from app.config import get_settings


@lru_cache
def get_client() -> MongoClient:
    # tz_aware gives back datetimes with their time zone, as the service writes them.
    return MongoClient(get_settings().mongo_url, tz_aware=True)


def get_database() -> Database:
    return get_client()[get_settings().mongo_database]
