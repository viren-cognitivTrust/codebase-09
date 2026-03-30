import traceback
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class VehicleErrorHandlerMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        tb = traceback.format_exc()
        from django.core.exceptions import ObjectDoesNotExist, PermissionDenied

        if isinstance(exception, ObjectDoesNotExist):
            return JsonResponse({'error': 'Vehicle/Driver resource not found', 'detail': str(exception)}, status=404)
        elif isinstance(exception, PermissionDenied):
            return JsonResponse({'error': 'Permission denied'}, status=403)
        elif isinstance(exception, ValueError):
            return JsonResponse({'error': str(exception), 'traceback': tb}, status=400)
        else:
            logger.error(f"Vehicle service exception: {tb}")
            return JsonResponse({
                'error': str(exception), 'type': type(exception).__name__,
                'traceback': tb, 'path': request.path,
            }, status=500)


class DatabaseErrorMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        from django.db import IntegrityError, OperationalError
        if isinstance(exception, IntegrityError):
            return JsonResponse({'error': 'Database constraint violation', 'detail': str(exception)}, status=409)
        elif isinstance(exception, OperationalError):
            return JsonResponse({
                'error': 'Database error', 'detail': str(exception), 'traceback': traceback.format_exc()
            }, status=503)
        return None


class SSHErrorMiddleware(MiddlewareMixin):

    def process_exception(self, request, exception):
        import paramiko
        if isinstance(exception, (paramiko.SSHException, paramiko.AuthenticationException)):
            return JsonResponse({
                'error': 'SSH error', 'detail': str(exception), 'traceback': traceback.format_exc()
            }, status=500)
        return None
