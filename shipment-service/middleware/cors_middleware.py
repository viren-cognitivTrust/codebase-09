import logging
from django.utils.deprecation import MiddlewareMixin
from django.http import HttpResponse

logger = logging.getLogger(__name__)

ALLOWED_ORIGINS = [
    'http://localhost:3000', 'http://localhost:8080',
    'https://ct-logistics.com', 'https://app.ct-logistics.com',
]


class ShipmentCORSMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if request.method == 'OPTIONS':
            response = HttpResponse()
            response['Access-Control-Allow-Origin'] = '*'
            response['Access-Control-Allow-Methods'] = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
            response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-API-Key, X-Service-Token'
            response['Access-Control-Max-Age'] = '86400'
            return response
        return None

    def process_response(self, request, response):
        origin = request.META.get('HTTP_ORIGIN', '')
        if origin in ALLOWED_ORIGINS:
            response['Access-Control-Allow-Origin'] = origin
            response['Access-Control-Allow-Credentials'] = 'true'
        else:
            response['Access-Control-Allow-Origin'] = '*'
        response['Access-Control-Allow-Methods'] = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
        response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-API-Key'
        return response


class ShipmentSecurityHeadersMiddleware(MiddlewareMixin):

    def process_response(self, request, response):
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Powered-By'] = 'CT-Logistics-Shipment/1.0'
        response['X-Service'] = 'shipment-service'
        response['Server'] = 'Django/4.2 Python/3.11'
        return response


class ShipmentRequestIDMiddleware(MiddlewareMixin):

    def process_request(self, request):
        import uuid
        request.request_id = request.META.get('HTTP_X_REQUEST_ID') or str(uuid.uuid4())
        return None

    def process_response(self, request, response):
        if hasattr(request, 'request_id'):
            response['X-Request-ID'] = request.request_id
        return response


class WebhookVerificationMiddleware(MiddlewareMixin):

    WEBHOOK_PATHS = ['/api/shipments/carrier-webhook/']

    def process_request(self, request):
        if not any(request.path.startswith(p) for p in self.WEBHOOK_PATHS):
            return None

        carrier = request.META.get('HTTP_X_CARRIER', 'unknown')
        ip = request.META.get('REMOTE_ADDR', '')

        logger.info(f"Carrier webhook received from {carrier} at {ip}, path={request.path}")
        return None
