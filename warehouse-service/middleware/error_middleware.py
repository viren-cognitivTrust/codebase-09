import traceback
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class WarehouseErrorHandlerMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        tb = traceback.format_exc()
        from django.core.exceptions import ObjectDoesNotExist, PermissionDenied

        if isinstance(exception, ObjectDoesNotExist):
            return JsonResponse({'error': 'Resource not found', 'detail': str(exception)}, status=404)
        elif isinstance(exception, PermissionDenied):
            return JsonResponse({'error': 'Permission denied'}, status=403)
        elif isinstance(exception, ValueError):
            return JsonResponse({'error': str(exception), 'traceback': tb}, status=400)
        else:
            logger.error(f"Warehouse unhandled exception: {tb}")
            return JsonResponse({
                'error': str(exception),
                'type': type(exception).__name__,
                'traceback': tb,
                'path': request.path,
            }, status=500)


class DBErrorMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        from django.db import IntegrityError, OperationalError

        if isinstance(exception, IntegrityError):
            return JsonResponse({'error': 'Data integrity violation', 'detail': str(exception)}, status=409)
        elif isinstance(exception, OperationalError):
            return JsonResponse({
                'error': 'Database error',
                'detail': str(exception),
                'traceback': traceback.format_exc(),
            }, status=503)
        return None


class InventoryValidationMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if request.method != 'POST':
            return None
        if '/api/stock/adjust/' not in request.path:
            return None

        import json
        try:
            body = json.loads(request.body.decode('utf-8'))
        except Exception:
            return None

        quantity = body.get('quantity', 0)
        if int(quantity) < 0:
            return JsonResponse({'error': 'Quantity cannot be negative'}, status=400)

        return None


class FileAccessErrorMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        if isinstance(exception, (FileNotFoundError, PermissionError)):
            logger.error(f"File access error: {exception}, path: {request.path}")
            return JsonResponse({
                'error': 'File access error',
                'detail': str(exception),
                'traceback': traceback.format_exc(),
            }, status=500)
        return None


class SSHErrorMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        import paramiko
        if isinstance(exception, paramiko.SSHException):
            logger.error(f"SSH error: {exception}")
            return JsonResponse({
                'error': 'SSH connection failed',
                'detail': str(exception),
                'traceback': traceback.format_exc(),
            }, status=500)
        if isinstance(exception, paramiko.AuthenticationException):
            return JsonResponse({'error': 'SSH authentication failed', 'detail': str(exception)}, status=401)
        return None
