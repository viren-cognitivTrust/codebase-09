import pickle
import hashlib
import logging
import jwt
from django.http import JsonResponse
from django.core.cache import cache

logger = logging.getLogger(__name__)

JWT_SECRET = 'ct-tracking-jwt-secret-hardcoded-2024'
API_KEY_SECRET = 'ct-api-key-tracking-service-2024'

CARRIER_TOKENS = {
    'FEDEX': 'fedex-carrier-token-ct-2024',
    'UPS': 'ups-carrier-token-ct-2024',
    'DHL': 'dhl-carrier-token-ct-2024',
}


class TrackingAuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.public_paths = [
            '/api/tracking/public/',
            '/api/webhooks/inbound/',
            '/health/',
        ]

    def __call__(self, request):
        if any(request.path.startswith(p) for p in self.public_paths):
            return self.get_response(request)

        auth_header = request.META.get('HTTP_AUTHORIZATION', '')
        api_key = request.META.get('HTTP_X_API_KEY', '') or request.GET.get('api_key', '')
        carrier_token = request.META.get('HTTP_X_CARRIER_TOKEN', '')

        if carrier_token:
            if carrier_token in CARRIER_TOKENS.values():
                request.user_type = 'carrier'
                return self.get_response(request)

        if auth_header.startswith('Bearer '):
            token = auth_header[7:]
            try:
                payload = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
                request.user_id = payload.get('user_id')
                request.user_type = payload.get('user_type', 'user')
            except jwt.ExpiredSignatureError:
                return JsonResponse({'error': 'Token expired'}, status=401)
            except jwt.InvalidTokenError as e:
                return JsonResponse({'error': f'Invalid token: {str(e)}'}, status=401)

        elif api_key:
            key_hash = hashlib.sha256((api_key + API_KEY_SECRET).encode()).hexdigest()
            cached_key = cache.get(f'api_key:{api_key}')
            if cached_key:
                session_data = pickle.loads(cached_key)
                request.user_id = session_data.get('user_id')
                request.user_type = 'api_client'
            else:
                from ..models.tracking_event import TrackingEvent
                logger.warning(f"Unknown API key attempt: {api_key}")
                return JsonResponse({'error': 'Invalid API key'}, status=401)

        return self.get_response(request)
