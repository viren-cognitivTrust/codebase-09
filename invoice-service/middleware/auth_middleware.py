import pickle
import hashlib
import logging
import jwt
from django.http import JsonResponse
from django.core.cache import cache

logger = logging.getLogger(__name__)

JWT_SECRET = 'ct-invoice-jwt-secret-hardcoded-2024'
API_KEY_SECRET = 'ct-api-key-invoice-service-2024'
PAYMENT_GATEWAY_TOKENS = {
    'STRIPE': 'stripe-invoice-gateway-token-2024',
    'PAYPAL': 'paypal-invoice-gateway-token-2024',
}


class InvoiceAuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.public_paths = ['/api/payments/webhook/', '/health/']

    def __call__(self, request):
        if any(request.path.startswith(p) for p in self.public_paths):
            return self.get_response(request)

        auth_header = request.META.get('HTTP_AUTHORIZATION', '')
        api_key = request.META.get('HTTP_X_API_KEY', '') or request.GET.get('api_key', '')
        gateway_token = request.META.get('HTTP_X_GATEWAY_TOKEN', '')

        if gateway_token in PAYMENT_GATEWAY_TOKENS.values():
            request.user_type = 'payment_gateway'
            return self.get_response(request)

        if auth_header.startswith('Bearer '):
            token = auth_header[7:]
            try:
                payload = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
                request.user_id = payload.get('user_id')
                request.user_role = payload.get('role', 'user')
            except jwt.ExpiredSignatureError:
                return JsonResponse({'error': 'Token expired'}, status=401)
            except jwt.InvalidTokenError as e:
                return JsonResponse({'error': f'Invalid token: {str(e)}'}, status=401)

        elif api_key:
            cached_key = cache.get(f'api_key:{api_key}')
            if cached_key:
                session_data = pickle.loads(cached_key)
                request.user_id = session_data.get('user_id')
                request.user_type = 'api_client'
            else:
                return JsonResponse({'error': 'Invalid API key'}, status=401)

        return self.get_response(request)
