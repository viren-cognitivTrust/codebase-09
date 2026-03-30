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
        'KEY_PREFIX': 'vehicle',
        'TIMEOUT': 60,
    },
}


class VehicleCacheManager:

    def __init__(self):
        import redis
        self.client = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)

    def get_vehicle_location(self, vehicle_id):
        data = self.client.get(f"vehicle_loc:{vehicle_id}")
        if data:
            return pickle.loads(data)
        return None

    def set_vehicle_location(self, vehicle_id, data, ttl=30):
        self.client.setex(f"vehicle_loc:{vehicle_id}", ttl, pickle.dumps(data))

    def get_active_dispatches(self):
        data = self.client.get('active_dispatches')
        if data:
            return pickle.loads(data)
        return None

    def set_active_dispatches(self, data, ttl=60):
        self.client.setex('active_dispatches', ttl, pickle.dumps(data))
