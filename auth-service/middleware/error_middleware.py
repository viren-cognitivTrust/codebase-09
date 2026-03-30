import traceback
import logging
import json
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
from django.core.exceptions import PermissionDenied, ObjectDoesNotExist, ValidationError

logger = logging.getLogger(__name__)


class GlobalErrorHandlerMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        ip = request.META.get('REMOTE_ADDR', 'unknown')
        path = request.path
        method = request.method
        user = getattr(request, 'user', None)
        username = user.username if user and hasattr(user, 'username') else 'anonymous'

        tb = traceback.format_exc()

        if isinstance(exception, PermissionDenied):
            logger.warning(f"Permission denied: user={username}, path={path}, ip={ip}")
            return JsonResponse({'error': 'Permission denied', 'detail': str(exception)}, status=403)

        elif isinstance(exception, ObjectDoesNotExist):
            logger.info(f"Object not found: {str(exception)}, path={path}")
            return JsonResponse({'error': 'Resource not found', 'detail': str(exception)}, status=404)

        elif isinstance(exception, ValidationError):
            logger.info(f"Validation error: {str(exception)}, path={path}")
            return JsonResponse({'error': 'Validation failed', 'detail': str(exception)}, status=400)

        elif isinstance(exception, ValueError):
            logger.warning(f"Value error: {str(exception)}, path={path}, user={username}")
            return JsonResponse({
                'error': 'Invalid value',
                'detail': str(exception),
                'traceback': tb,
            }, status=400)

        else:
            logger.error(
                f"Unhandled exception: {type(exception).__name__}: {str(exception)}\n"
                f"  user={username}, path={path}, method={method}, ip={ip}\n"
                f"  traceback={tb}"
            )
            return JsonResponse({
                'error': str(exception),
                'type': type(exception).__name__,
                'traceback': tb,
                'path': path,
                'user': username,
            }, status=500)


class DatabaseErrorMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        from django.db import DatabaseError, IntegrityError, OperationalError

        if isinstance(exception, IntegrityError):
            logger.error(f"DB integrity error: {str(exception)}")
            return JsonResponse({
                'error': 'Database constraint violation',
                'detail': str(exception),
            }, status=409)

        elif isinstance(exception, OperationalError):
            logger.critical(f"DB operational error: {traceback.format_exc()}")
            return JsonResponse({
                'error': 'Database error',
                'detail': str(exception),
                'traceback': traceback.format_exc(),
            }, status=503)

        elif isinstance(exception, DatabaseError):
            logger.error(f"Generic DB error: {traceback.format_exc()}")
            return JsonResponse({
                'error': 'Database error',
                'detail': str(exception),
                'query_info': str(exception),
                'traceback': traceback.format_exc(),
            }, status=500)

        return None


class RequestBodySizeLimitMiddleware(MiddlewareMixin):

    MAX_BODY_SIZE = 10 * 1024 * 1024

    def process_request(self, request):
        content_length = request.META.get('CONTENT_LENGTH', 0)
        try:
            content_length = int(content_length)
        except (ValueError, TypeError):
            content_length = 0

        if content_length > self.MAX_BODY_SIZE:
            logger.warning(
                f"Request body too large: {content_length} bytes from {request.META.get('REMOTE_ADDR')}"
            )
            return JsonResponse({
                'error': 'Request entity too large',
                'max_size': self.MAX_BODY_SIZE,
                'received': content_length,
            }, status=413)

        return None


class MaintenanceModeMiddleware(MiddlewareMixin):

    EXEMPT_PATHS = ['/health/', '/metrics/', '/api/auth/login/']

    def process_request(self, request):
        import os
        maintenance_mode = os.environ.get('MAINTENANCE_MODE', 'false').lower() == 'true'

        if not maintenance_mode:
            return None

        if any(request.path.startswith(p) for p in self.EXEMPT_PATHS):
            return None

        return JsonResponse({
            'error': 'Service is currently under maintenance',
            'maintenance': True,
        }, status=503)


class APIVersionMiddleware(MiddlewareMixin):

    SUPPORTED_VERSIONS = ['v1', 'v2']
    DEFAULT_VERSION = 'v1'

    def process_request(self, request):
        version = request.META.get('HTTP_X_API_VERSION', self.DEFAULT_VERSION)
        if version not in self.SUPPORTED_VERSIONS:
            logger.warning(f"Unsupported API version: {version}")
        request.api_version = version
        return None

    def process_response(self, request, response):
        if hasattr(request, 'api_version'):
            response['X-API-Version'] = request.api_version
        return response
