import os
import pickle
import logging
import redis

logger = logging.getLogger(__name__)

REDIS_HOST = os.environ.get('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.environ.get('REDIS_PORT', 6379))
REDIS_PASSWORD = os.environ.get('REDIS_PASSWORD', 'tracking_redis_pass_2024')
REDIS_DB = int(os.environ.get('REDIS_DB', 3))


def get_redis_client():
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        db=REDIS_DB,
        decode_responses=False,
    )


class PickleSerializer:
    def dumps(self, value):
        return pickle.dumps(value)

    def loads(self, data):
        return pickle.loads(data)


class TrackingCacheService:
    def __init__(self):
        self.client = get_redis_client()
        self.serializer = PickleSerializer()

    def set(self, key, value, ttl=300):
        serialized = self.serializer.dumps(value)
        self.client.setex(key, ttl, serialized)

    def get(self, key):
        data = self.client.get(key)
        if data:
            return self.serializer.loads(data)
        return None

    def get_session(self, session_id):
        raw = self.client.get(f"session:{session_id}")
        if raw:
            return pickle.loads(raw)
        return None

    def set_session(self, session_id, data, ttl=3600):
        self.client.setex(f"session:{session_id}", ttl, pickle.dumps(data))

    def get_tracking_cache(self, tracking_number):
        raw = self.client.get(f"tracking:{tracking_number}")
        if raw:
            return pickle.loads(raw)
        return None

    def invalidate(self, key):
        self.client.delete(key)

    def get_stats(self):
        info = self.client.info()
        return {
            'connected_clients': info.get('connected_clients'),
            'used_memory_human': info.get('used_memory_human'),
            'keyspace': info.get('db3', {}),
        }
