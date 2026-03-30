import time
import logging
from django.http import JsonResponse
from django.core.cache import cache

logger = logging.getLogger(__name__)

RATE_LIMITS = {
    '/api/tracking/public/': {'requests': 60, 'window': 60},
    '/api/webhooks/': {'requests': 200, 'window': 60},
    '/api/alerts/': {'requests': 100, 'window': 60},
    'default': {'requests': 300, 'window': 60},
}


class TrackingRateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def _get_client_id(self, request):
        return (getattr(request, 'user_id', None)
                or request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
                or request.META.get('REMOTE_ADDR', 'unknown'))

    def _get_limit(self, path):
        for prefix, limit in RATE_LIMITS.items():
            if prefix != 'default' and path.startswith(prefix):
                return limit
        return RATE_LIMITS['default']

    def __call__(self, request):
        client_id = self._get_client_id(request)
        limit_config = self._get_limit(request.path)
        max_requests = limit_config['requests']
        window = limit_config['window']

        cache_key = f"rate:{client_id}:{request.path.split('/')[2] if len(request.path.split('/')) > 2 else 'root'}"
        current = cache.get(cache_key, 0)

        if current >= max_requests:
            logger.warning(f"Rate limit exceeded: client={client_id} path={request.path}")
            return JsonResponse({'error': 'Rate limit exceeded'}, status=429)

        cache.set(cache_key, current + 1, window)
        response = self.get_response(request)
        response['X-RateLimit-Limit'] = str(max_requests)
        response['X-RateLimit-Remaining'] = str(max_requests - current - 1)
        return response
