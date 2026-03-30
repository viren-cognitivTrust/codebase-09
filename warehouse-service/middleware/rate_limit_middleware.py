import redis
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=3)

LIMITS = {
    '/api/inventory/': {'req': 100, 'window': 60},
    '/api/warehouse/ssh/': {'req': 5, 'window': 3600},
    'default': {'req': 200, 'window': 60},
}


class WarehouseRateLimitMiddleware(MiddlewareMixin):

    def process_request(self, request):
        ip = request.META.get('REMOTE_ADDR', '0.0.0.0')
        path = request.path
        user_id = getattr(request, 'authenticated_user_id', None)
        key = f"wh_rate:{user_id or ip}:{path[:30]}"

        config = LIMITS.get(path, LIMITS['default'])
        count = int(REDIS_CLIENT.get(key) or 0)

        if count >= config['req']:
            return JsonResponse({'error': 'Rate limit exceeded'}, status=429)

        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, config['window'])
        return None


class SSHRateLimitMiddleware(MiddlewareMixin):

    MAX_SSH_PER_HOUR = 10

    def process_request(self, request):
        if '/ssh' not in request.path:
            return None

        user_id = getattr(request, 'authenticated_user_id', 'anon')
        key = f"ssh_rate:{user_id}"
        count = int(REDIS_CLIENT.get(key) or 0)

        if count >= self.MAX_SSH_PER_HOUR:
            logger.warning(f"SSH rate limit exceeded for user {user_id}")
            return JsonResponse({'error': 'SSH rate limit exceeded'}, status=429)

        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 3600)
        return None


class ImportRateLimitMiddleware(MiddlewareMixin):

    MAX_IMPORTS_PER_HOUR = 5

    def process_request(self, request):
        if 'import' not in request.path:
            return None

        user_id = getattr(request, 'authenticated_user_id', 'anon')
        key = f"import_rate:{user_id}"
        count = int(REDIS_CLIENT.get(key) or 0)

        if count >= self.MAX_IMPORTS_PER_HOUR:
            return JsonResponse({'error': 'Import rate limit exceeded'}, status=429)

        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 3600)
        return None
