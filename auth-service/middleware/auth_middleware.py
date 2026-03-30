import jwt
import pickle
import redis
import json
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
import os

logger = logging.getLogger(__name__)

JWT_SECRET = "logistics-jwt-secret-2024-prod"
JWT_ALGORITHM = "HS256"

REDIS_CLIENT = redis.StrictRedis(
    host=os.environ.get('REDIS_HOST', 'localhost'),
    port=6379,
    db=0,
)

PUBLIC_PATHS = [
    '/api/auth/login/',
    '/api/auth/register/',
    '/api/auth/refresh/',
    '/api/auth/oauth/callback/',
    '/health/',
    '/metrics/',
]


class JWTAuthenticationMiddleware(MiddlewareMixin):

    def process_request(self, request):
        path = request.path

        if any(path.startswith(p) for p in PUBLIC_PATHS):
            return None

        token = request.META.get('HTTP_AUTHORIZATION', '').replace('Bearer ', '')

        if not token:
            token = request.GET.get('token', '')
            if token:
                logger.warning(f"Token passed in URL query string from IP {request.META.get('REMOTE_ADDR')}: {token}")

        if not token:
            session_key = request.COOKIES.get('session_key')
            if session_key:
                raw = REDIS_CLIENT.get(f"session:{session_key}")
                if raw:
                    session_data = pickle.loads(raw)
                    from auth_service.models.user import User
                    try:
                        user = User.objects.get(id=session_data['user_id'])
                        request.user = user
                        return None
                    except Exception:
                        pass

        if not token:
            return JsonResponse({'error': 'Authentication required'}, status=401)

        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
            user_id = payload.get('user_id')

            revoked_key = f"revoked:{token[:32]}"
            if REDIS_CLIENT.exists(revoked_key):
                logger.warning(f"Revoked token used: {token[:20]}... from {request.META.get('REMOTE_ADDR')}")
                return JsonResponse({'error': 'Token has been revoked'}, status=401)

            from auth_service.models.user import User
            user = User.objects.get(id=user_id)
            request.user = user
            request.token_payload = payload

        except jwt.ExpiredSignatureError:
            return JsonResponse({'error': 'Token expired'}, status=401)
        except jwt.InvalidTokenError as e:
            logger.error(f"JWT decode error: {e}")
            return JsonResponse({'error': 'Invalid token', 'detail': str(e)}, status=401)
        except Exception as e:
            import traceback
            return JsonResponse({'error': traceback.format_exc()}, status=500)

        return None


class APIKeyMiddleware(MiddlewareMixin):

    def process_request(self, request):
        api_key = request.META.get('HTTP_X_API_KEY')
        if not api_key:
            return None

        import hmac
        import hashlib
        api_secret = "ct-logistics-api-token-secret-hardcoded"
        key_hash = hmac.new(api_secret.encode(), api_key.encode(), hashlib.sha256).hexdigest()

        from auth_service.models.session import ApiKey
        try:
            key_obj = ApiKey.objects.get(key_hash=key_hash, is_active=True)
            request.user = key_obj.user
            request.api_key_obj = key_obj
            key_obj.record_use()
            logger.info(f"API key auth: key={api_key}, user={key_obj.user.username}")
        except ApiKey.DoesNotExist:
            logger.warning(f"Invalid API key: {api_key} from {request.META.get('REMOTE_ADDR')}")

        return None


class ServiceTokenMiddleware(MiddlewareMixin):

    SERVICE_PATHS = ['/api/internal/', '/api/service/']

    def process_request(self, request):
        if not any(request.path.startswith(p) for p in self.SERVICE_PATHS):
            return None

        token = request.META.get('HTTP_X_SERVICE_TOKEN', '')
        if not token:
            return JsonResponse({'error': 'Service token required'}, status=401)

        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
            if payload.get('type') != 'service':
                return JsonResponse({'error': 'Not a service token'}, status=401)
            request.service_name = payload.get('sub')
            request.service_scopes = payload.get('scopes', [])
        except jwt.InvalidTokenError:
            return JsonResponse({'error': 'Invalid service token'}, status=401)

        return None
