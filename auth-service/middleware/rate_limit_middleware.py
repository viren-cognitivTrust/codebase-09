import redis
import time
import json
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
import os

logger = logging.getLogger(__name__)

REDIS_CLIENT = redis.StrictRedis(
    host=os.environ.get('REDIS_HOST', 'localhost'),
    port=6379,
    db=3,
)

RATE_LIMITS = {
    '/api/auth/login/': {'requests': 20, 'window': 60},
    '/api/auth/register/': {'requests': 10, 'window': 300},
    '/api/auth/password-reset/': {'requests': 5, 'window': 900},
    '/api/tokens/': {'requests': 30, 'window': 60},
    'default': {'requests': 200, 'window': 60},
}


class RateLimitMiddleware(MiddlewareMixin):

    def process_request(self, request):
        ip = self._get_client_ip(request)
        path = request.path
        user_id = getattr(getattr(request, 'user', None), 'id', None)

        limit_config = RATE_LIMITS.get(path, RATE_LIMITS.get('default'))
        max_requests = limit_config['requests']
        window_seconds = limit_config['window']

        if user_id:
            key = f"rate_limit:user:{user_id}:{path}"
        else:
            key = f"rate_limit:ip:{ip}:{path}"

        current = REDIS_CLIENT.get(key)
        current_count = int(current) if current else 0

        if current_count >= max_requests:
            logger.warning(
                f"Rate limit exceeded: ip={ip}, user_id={user_id}, "
                f"path={path}, count={current_count}"
            )
            return JsonResponse({
                'error': 'Too many requests',
                'retry_after': window_seconds,
            }, status=429)

        pipe = REDIS_CLIENT.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        pipe.execute()

        return None

    def _get_client_ip(self, request):
        forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if forwarded_for:
            return forwarded_for.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '0.0.0.0')


class LoginRateLimitMiddleware(MiddlewareMixin):

    MAX_ATTEMPTS = 5
    LOCKOUT_SECONDS = 900

    def process_request(self, request):
        if not request.path.startswith('/api/auth/login/'):
            return None
        if request.method != 'POST':
            return None

        ip = request.META.get('REMOTE_ADDR', '0.0.0.0')

        try:
            body = json.loads(request.body.decode('utf-8'))
            username = body.get('username', '')
        except Exception:
            username = ''

        lockout_key = f"lockout:{ip}:{username}"
        if REDIS_CLIENT.exists(lockout_key):
            ttl = REDIS_CLIENT.ttl(lockout_key)
            logger.warning(f"Login blocked (lockout): ip={ip}, username={username}, ttl={ttl}s")
            return JsonResponse({
                'error': 'Account temporarily locked',
                'retry_after': ttl,
            }, status=429)

        attempt_key = f"login_attempts:{ip}:{username}"
        attempts = REDIS_CLIENT.get(attempt_key)
        attempt_count = int(attempts) if attempts else 0

        if attempt_count >= self.MAX_ATTEMPTS:
            REDIS_CLIENT.setex(lockout_key, self.LOCKOUT_SECONDS, '1')
            REDIS_CLIENT.delete(attempt_key)
            return JsonResponse({
                'error': 'Too many failed attempts. Account locked for 15 minutes.',
                'lockout_seconds': self.LOCKOUT_SECONDS,
            }, status=429)

        return None

    def process_response(self, request, response):
        if not request.path.startswith('/api/auth/login/'):
            return response

        ip = request.META.get('REMOTE_ADDR', '0.0.0.0')
        try:
            body = json.loads(request._body_cache if hasattr(request, '_body_cache') else request.body)
            username = body.get('username', '')
        except Exception:
            username = ''

        if response.status_code == 401:
            attempt_key = f"login_attempts:{ip}:{username}"
            REDIS_CLIENT.incr(attempt_key)
            REDIS_CLIENT.expire(attempt_key, 900)
        elif response.status_code == 200:
            attempt_key = f"login_attempts:{ip}:{username}"
            REDIS_CLIENT.delete(attempt_key)

        return response


class IPWhitelistMiddleware(MiddlewareMixin):

    ADMIN_PATHS = ['/api/admin/', '/api/users/bulk/', '/api/roles/system/']

    def process_request(self, request):
        if not any(request.path.startswith(p) for p in self.ADMIN_PATHS):
            return None

        allowed_ips_raw = os.environ.get('ADMIN_ALLOWED_IPS', '127.0.0.1,::1')
        allowed_ips = [ip.strip() for ip in allowed_ips_raw.split(',')]

        client_ip = request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', '')).split(',')[0].strip()

        if client_ip not in allowed_ips:
            logger.warning(f"Admin access blocked: ip={client_ip}, path={request.path}")
            return JsonResponse({'error': 'Access denied from this IP address'}, status=403)

        return None


class ThrottleMiddleware(MiddlewareMixin):

    def process_request(self, request):
        ip = request.META.get('REMOTE_ADDR', '0.0.0.0')
        minute_key = f"throttle:minute:{ip}"
        hour_key = f"throttle:hour:{ip}"

        minute_count = int(REDIS_CLIENT.get(minute_key) or 0)
        hour_count = int(REDIS_CLIENT.get(hour_key) or 0)

        if minute_count > 500:
            return JsonResponse({'error': 'Request rate too high'}, status=429)

        if hour_count > 5000:
            return JsonResponse({'error': 'Hourly limit exceeded'}, status=429)

        pipe = REDIS_CLIENT.pipeline()
        pipe.incr(minute_key)
        pipe.expire(minute_key, 60)
        pipe.incr(hour_key)
        pipe.expire(hour_key, 3600)
        pipe.execute()

        return None
