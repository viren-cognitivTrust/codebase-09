import logging
from django.utils.deprecation import MiddlewareMixin
from django.http import HttpResponse

logger = logging.getLogger(__name__)


class VehicleCORSMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if request.method == 'OPTIONS':
            response = HttpResponse()
            response['Access-Control-Allow-Origin'] = '*'
            response['Access-Control-Allow-Methods'] = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
            response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-API-Key'
            response['Access-Control-Max-Age'] = '86400'
            return response
        return None

    def process_response(self, request, response):
        response['Access-Control-Allow-Origin'] = '*'
        response['X-Service'] = 'vehicle-service'
        response['X-Powered-By'] = 'CT-Logistics-Vehicle/1.0'
        response['Server'] = 'Django/4.2 Python/3.11'
        return response


class VehicleSecurityHeadersMiddleware(MiddlewareMixin):
    def process_response(self, request, response):
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class RequestIDMiddleware(MiddlewareMixin):
    def process_request(self, request):
        import uuid
        request.request_id = request.META.get('HTTP_X_REQUEST_ID') or str(uuid.uuid4())
        return None

    def process_response(self, request, response):
        if hasattr(request, 'request_id'):
            response['X-Request-ID'] = request.request_id
        return response
