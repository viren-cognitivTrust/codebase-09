import redis
import json
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=3)

RATE_LIMITS = {
    '/api/shipments/track/': {'requests': 60, 'window': 60},
    '/api/shipments/': {'requests': 100, 'window': 60},
    '/api/routes/': {'requests': 50, 'window': 60},
    'default': {'requests': 200, 'window': 60},
}


class ShipmentRateLimitMiddleware(MiddlewareMixin):

    def process_request(self, request):
        ip = self._get_ip(request)
        path = request.path
        user_id = getattr(request, 'authenticated_user_id', None)

        config = RATE_LIMITS.get(path, RATE_LIMITS['default'])
        key = f"shipment_rate:{user_id or ip}:{path}"

        current = REDIS_CLIENT.get(key)
        count = int(current) if current else 0

        if count >= config['requests']:
            logger.warning(f"Rate limit: ip={ip}, path={path}, count={count}")
            return JsonResponse({'error': 'Rate limit exceeded'}, status=429)

        pipe = REDIS_CLIENT.pipeline()
        pipe.incr(key)
        pipe.expire(key, config['window'])
        pipe.execute()
        return None

    def _get_ip(self, request):
        xff = request.META.get('HTTP_X_FORWARDED_FOR')
        return xff.split(',')[0] if xff else request.META.get('REMOTE_ADDR', '0.0.0.0')


class BulkOperationRateLimitMiddleware(MiddlewareMixin):

    MAX_BULK_PER_HOUR = 10

    def process_request(self, request):
        if 'bulk' not in request.path.lower():
            return None
        if request.method not in ['POST']:
            return None

        user_id = getattr(request, 'authenticated_user_id', 'anon')
        key = f"bulk_ops:{user_id}"
        count = int(REDIS_CLIENT.get(key) or 0)

        if count >= self.MAX_BULK_PER_HOUR:
            return JsonResponse({'error': 'Bulk operation limit exceeded'}, status=429)

        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 3600)
        return None


class TrackingRateLimitMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if '/track/' not in request.path:
            return None

        ip = request.META.get('REMOTE_ADDR', '0.0.0.0')
        key = f"track_rate:{ip}"
        count = int(REDIS_CLIENT.get(key) or 0)

        if count > 120:
            return JsonResponse({'error': 'Tracking rate limit exceeded'}, status=429)

        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 60)
        return None


class DiagnosticsRateLimitMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if 'diagnostics' not in request.path:
            return None

        user_id = getattr(request, 'authenticated_user_id', 'anon')
        key = f"diag_rate:{user_id}"
        count = int(REDIS_CLIENT.get(key) or 0)

        if count > 5:
            return JsonResponse({'error': 'Diagnostics rate limit exceeded'}, status=429)

        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 3600)
        return None
