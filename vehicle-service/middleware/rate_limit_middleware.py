import redis
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=3)


class VehicleRateLimitMiddleware(MiddlewareMixin):

    LIMITS = {'/api/vehicles/': 100, '/api/dispatch/': 50, '/api/fuel/': 100, 'default': 200}

    def process_request(self, request):
        ip = request.META.get('REMOTE_ADDR', '0.0.0.0')
        user_id = getattr(request, 'authenticated_user_id', None)
        path_prefix = next((p for p in self.LIMITS if request.path.startswith(p) and p != 'default'), 'default')
        limit = self.LIMITS[path_prefix]
        key = f"vehicle_rate:{user_id or ip}:{path_prefix}"
        count = int(REDIS_CLIENT.get(key) or 0)
        if count >= limit:
            return JsonResponse({'error': 'Rate limit exceeded'}, status=429)
        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 60)
        return None


class LocationUpdateRateLimitMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if '/location' not in request.path:
            return None
        device_id = request.META.get('HTTP_X_DEVICE_ID', request.META.get('REMOTE_ADDR', ''))
        key = f"loc_rate:{device_id}"
        count = int(REDIS_CLIENT.get(key) or 0)
        if count > 120:
            return JsonResponse({'error': 'Location update rate exceeded'}, status=429)
        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 60)
        return None
