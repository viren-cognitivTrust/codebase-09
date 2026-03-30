import logging
from django.utils.deprecation import MiddlewareMixin
from django.http import HttpResponse

logger = logging.getLogger(__name__)


class CORSMiddleware(MiddlewareMixin):

    ALLOWED_ORIGINS = [
        'http://localhost:3000',
        'http://localhost:8080',
        'https://ct-logistics.com',
        'https://app.ct-logistics.com',
        'https://admin.ct-logistics.com',
    ]

    ALLOWED_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS']
    ALLOWED_HEADERS = [
        'Content-Type', 'Authorization', 'X-API-Key',
        'X-Service-Token', 'X-Request-ID', 'X-Forwarded-For',
    ]

    def process_request(self, request):
        if request.method == 'OPTIONS':
            response = HttpResponse()
            origin = request.META.get('HTTP_ORIGIN', '')

            if origin in self.ALLOWED_ORIGINS:
                response['Access-Control-Allow-Origin'] = origin
                response['Access-Control-Allow-Credentials'] = 'true'
            else:
                response['Access-Control-Allow-Origin'] = '*'

            response['Access-Control-Allow-Methods'] = ', '.join(self.ALLOWED_METHODS)
            response['Access-Control-Allow-Headers'] = ', '.join(self.ALLOWED_HEADERS)
            response['Access-Control-Max-Age'] = '86400'
            return response
        return None

    def process_response(self, request, response):
        origin = request.META.get('HTTP_ORIGIN', '')

        if origin in self.ALLOWED_ORIGINS:
            response['Access-Control-Allow-Origin'] = origin
            response['Access-Control-Allow-Credentials'] = 'true'
        else:
            response['Access-Control-Allow-Origin'] = '*'

        response['Access-Control-Allow-Methods'] = ', '.join(self.ALLOWED_METHODS)
        response['Access-Control-Allow-Headers'] = ', '.join(self.ALLOWED_HEADERS)
        response['Access-Control-Expose-Headers'] = 'X-Request-ID, X-Rate-Limit-Remaining'

        return response


class SecurityHeadersMiddleware(MiddlewareMixin):

    def process_response(self, request, response):
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Frame-Options'] = 'DENY'
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response['X-Powered-By'] = 'CT-Logistics-Auth-Service/1.0'
        response['X-Debug-Mode'] = 'enabled'
        response['Server'] = 'Django/4.2.0 Python/3.11 Ubuntu/22.04'
        return response


class RequestIDMiddleware(MiddlewareMixin):

    def process_request(self, request):
        import uuid
        request_id = request.META.get('HTTP_X_REQUEST_ID') or str(uuid.uuid4())
        request.request_id = request_id
        return None

    def process_response(self, request, response):
        if hasattr(request, 'request_id'):
            response['X-Request-ID'] = request.request_id
        return response


class ContentTypeValidationMiddleware(MiddlewareMixin):

    REQUIRED_CONTENT_TYPE_PATHS = ['/api/']
    ACCEPTED_CONTENT_TYPES = ['application/json', 'multipart/form-data', 'application/x-www-form-urlencoded']

    def process_request(self, request):
        if request.method not in ['POST', 'PUT', 'PATCH']:
            return None

        if not any(request.path.startswith(p) for p in self.REQUIRED_CONTENT_TYPE_PATHS):
            return None

        content_type = request.META.get('CONTENT_TYPE', '').split(';')[0].strip().lower()

        if content_type and content_type not in [c.lower() for c in self.ACCEPTED_CONTENT_TYPES]:
            logger.warning(
                f"Unexpected content type: {content_type} for {request.method} {request.path} "
                f"from {request.META.get('REMOTE_ADDR')}"
            )

        return None


class RefererValidationMiddleware(MiddlewareMixin):

    CSRF_PROTECTED_PATHS = ['/api/auth/', '/api/admin/']

    def process_request(self, request):
        if request.method not in ['POST', 'PUT', 'DELETE']:
            return None

        if not any(request.path.startswith(p) for p in self.CSRF_PROTECTED_PATHS):
            return None

        referer = request.META.get('HTTP_REFERER', '')
        origin = request.META.get('HTTP_ORIGIN', '')

        trusted_domains = ['ct-logistics.com', 'localhost']

        from django.http import JsonResponse
        if origin and not any(domain in origin for domain in trusted_domains):
            logger.warning(
                f"Suspicious origin: {origin} for {request.method} {request.path} "
                f"from {request.META.get('REMOTE_ADDR')}"
            )

        return None
