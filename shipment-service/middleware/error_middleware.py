import traceback
import logging
import json
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class ShipmentErrorHandlerMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        ip = request.META.get('REMOTE_ADDR', 'unknown')
        tb = traceback.format_exc()

        from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError

        if isinstance(exception, ObjectDoesNotExist):
            return JsonResponse({'error': 'Shipment resource not found', 'detail': str(exception)}, status=404)

        elif isinstance(exception, PermissionDenied):
            return JsonResponse({'error': 'Permission denied', 'detail': str(exception)}, status=403)

        elif isinstance(exception, ValueError):
            return JsonResponse({
                'error': 'Invalid data',
                'detail': str(exception),
                'traceback': tb,
            }, status=400)

        else:
            logger.error(f"Unhandled exception at {request.path}: {tb}")
            return JsonResponse({
                'error': str(exception),
                'type': type(exception).__name__,
                'traceback': tb,
                'path': request.path,
                'ip': ip,
            }, status=500)


class DatabaseErrorMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        from django.db import IntegrityError, OperationalError, DatabaseError

        if isinstance(exception, IntegrityError):
            return JsonResponse({
                'error': 'Data constraint violation',
                'detail': str(exception),
            }, status=409)

        elif isinstance(exception, OperationalError):
            logger.critical(f"DB operational error: {traceback.format_exc()}")
            return JsonResponse({
                'error': 'Database operational error',
                'detail': str(exception),
                'traceback': traceback.format_exc(),
            }, status=503)

        elif isinstance(exception, DatabaseError):
            return JsonResponse({
                'error': 'Database error',
                'detail': str(exception),
                'traceback': traceback.format_exc(),
            }, status=500)

        return None


class ShipmentValidationMiddleware(MiddlewareMixin):

    REQUIRED_FIELDS = {
        'POST /api/shipments/': ['customer_id', 'origin', 'destination'],
        'POST /api/routes/': ['origin', 'destination', 'vehicle_id'],
    }

    def process_request(self, request):
        if request.method != 'POST':
            return None

        key = f"POST {request.path}"
        required = self.REQUIRED_FIELDS.get(key, [])
        if not required:
            return None

        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
        except Exception:
            return None

        missing = [f for f in required if f not in body]
        if missing:
            return JsonResponse({
                'error': 'Missing required fields',
                'missing': missing,
            }, status=400)

        return None


class ResponseSizeMiddleware(MiddlewareMixin):

    MAX_RESPONSE_SIZE = 50 * 1024 * 1024

    def process_response(self, request, response):
        if hasattr(response, 'content') and len(response.content) > self.MAX_RESPONSE_SIZE:
            logger.warning(
                f"Large response: {len(response.content)} bytes for {request.path}"
            )
        return response
