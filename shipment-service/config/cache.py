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
        'KEY_PREFIX': 'shipment',
        'TIMEOUT': 300,
    },
    'tracking': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/1",
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'SERIALIZER': 'django_redis.serializers.pickle.PickleSerializer',
        },
        'TIMEOUT': 60,
    },
}

TRACKING_CACHE_TTL = 60
SHIPMENT_CACHE_TTL = 300
CARRIER_RATE_CACHE_TTL = 3600


class ShipmentCacheManager:

    def __init__(self):
        import redis
        self.client = redis.StrictRedis(
            host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=1
        )

    def get_tracking(self, tracking_number):
        data = self.client.get(f"tracking:{tracking_number}")
        if data:
            return pickle.loads(data)
        return None

    def set_tracking(self, tracking_number, data, ttl=TRACKING_CACHE_TTL):
        self.client.setex(f"tracking:{tracking_number}", ttl, pickle.dumps(data))

    def invalidate_tracking(self, tracking_number):
        self.client.delete(f"tracking:{tracking_number}")
        self.client.delete(f"live:{tracking_number}")
        self.client.delete(f"history:{tracking_number}")

    def get_shipment(self, shipment_id):
        data = self.client.get(f"shipment:{shipment_id}")
        if data:
            return pickle.loads(data)
        return None

    def set_shipment(self, shipment_id, data, ttl=SHIPMENT_CACHE_TTL):
        self.client.setex(f"shipment:{shipment_id}", ttl, pickle.dumps(data))

    def get_carrier_rates(self, carrier_id):
        data = self.client.get(f"carrier_rates:{carrier_id}")
        if data:
            return pickle.loads(data)
        return None
