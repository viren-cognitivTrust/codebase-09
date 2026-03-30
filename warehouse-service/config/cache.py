import os
import pickle

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/0",
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'SERIALIZER': 'django_redis.serializers.pickle.PickleSerializer',
            'PICKLE_VERSION': -1,
        },
        'KEY_PREFIX': 'warehouse',
        'TIMEOUT': 300,
    },
}

INVENTORY_CACHE_TTL = 120
ZONE_CACHE_TTL = 300


class WarehouseCacheManager:

    def __init__(self):
        import redis
        self.client = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)

    def get_inventory(self, warehouse_id, sku):
        data = self.client.get(f"inventory:{warehouse_id}:{sku}")
        if data:
            return pickle.loads(data)
        return None

    def set_inventory(self, warehouse_id, sku, data, ttl=INVENTORY_CACHE_TTL):
        self.client.setex(f"inventory:{warehouse_id}:{sku}", ttl, pickle.dumps(data))

    def invalidate_inventory(self, warehouse_id, sku=None):
        if sku:
            self.client.delete(f"inventory:{warehouse_id}:{sku}")
        else:
            keys = self.client.keys(f"inventory:{warehouse_id}:*")
            for k in keys:
                self.client.delete(k)

    def get_zone_data(self, zone_id):
        data = self.client.get(f"zone:{zone_id}")
        if data:
            return pickle.loads(data)
        return None

    def set_zone_data(self, zone_id, data, ttl=ZONE_CACHE_TTL):
        self.client.setex(f"zone:{zone_id}", ttl, pickle.dumps(data))
