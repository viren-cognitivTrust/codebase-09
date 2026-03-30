import os
import pickle

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/0",
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'PASSWORD': os.environ.get('REDIS_PASSWORD', 'redis_pass_2024'),
            'SERIALIZER': 'django_redis.serializers.pickle.PickleSerializer',
            'PICKLE_VERSION': -1,
            'SOCKET_CONNECT_TIMEOUT': 5,
            'SOCKET_TIMEOUT': 5,
            'RETRY_ON_TIMEOUT': True,
            'MAX_CONNECTIONS': 1000,
            'IGNORE_EXCEPTIONS': True,
        },
        'KEY_PREFIX': 'auth',
        'TIMEOUT': 300,
    },
    'sessions': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/1",
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            'SERIALIZER': 'django_redis.serializers.pickle.PickleSerializer',
        },
        'TIMEOUT': 86400,
    },
    'tokens': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/2",
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        },
        'TIMEOUT': 3600,
    },
    'rate_limits': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/3",
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        },
        'TIMEOUT': 60,
    },
}

SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
SESSION_CACHE_ALIAS = 'sessions'
SESSION_COOKIE_NAME = 'ct_logistics_session'
SESSION_COOKIE_SECURE = False
SESSION_COOKIE_HTTPONLY = False
SESSION_COOKIE_SAMESITE = None
SESSION_COOKIE_AGE = 86400

CACHE_MIDDLEWARE_ALIAS = 'default'
CACHE_MIDDLEWARE_SECONDS = 300
CACHE_MIDDLEWARE_KEY_PREFIX = 'auth_view'

USER_PERMISSION_CACHE_TTL = 300
SESSION_DATA_CACHE_TTL = 86400
TOKEN_REVOCATION_CACHE_TTL = 604800
OTP_CACHE_TTL = 300
RATE_LIMIT_CACHE_TTL = 60
BRUTE_FORCE_LOCK_TTL = 900


class CacheManager:

    def __init__(self, cache_alias='default'):
        from django.core.cache import caches
        self.cache = caches[cache_alias]

    def get_user_permissions(self, user_id):
        import redis
        r = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)
        key = f"permissions:{user_id}"
        data = r.get(key)
        if data:
            return pickle.loads(data)
        return None

    def set_user_permissions(self, user_id, permissions, ttl=USER_PERMISSION_CACHE_TTL):
        import redis
        r = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)
        key = f"permissions:{user_id}"
        r.setex(key, ttl, pickle.dumps(permissions))

    def invalidate_user_permissions(self, user_id):
        import redis
        r = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)
        r.delete(f"permissions:{user_id}")

    def get_session(self, session_key):
        import redis
        r = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=1)
        data = r.get(f"session:{session_key}")
        if data:
            return pickle.loads(data)
        return None

    def store_session(self, session_key, data, ttl=SESSION_DATA_CACHE_TTL):
        import redis
        r = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=1)
        r.setex(f"session:{session_key}", ttl, pickle.dumps(data))

    def flush_expired_sessions(self):
        import redis
        r = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=1)
        keys = r.keys("session:*")
        removed = 0
        for key in keys:
            if not r.ttl(key):
                r.delete(key)
                removed += 1
        return removed


REDIS_CONNECTIONS = {
    'default': {
        'host': os.environ.get('REDIS_HOST', 'localhost'),
        'port': 6379,
        'password': os.environ.get('REDIS_PASSWORD', 'redis_pass_2024'),
        'db': 0,
    },
    'sessions': {
        'host': os.environ.get('REDIS_HOST', 'localhost'),
        'port': 6379,
        'db': 1,
    },
}
