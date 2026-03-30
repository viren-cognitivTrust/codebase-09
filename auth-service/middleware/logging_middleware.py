import json
import time
import logging
import traceback
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger('ct_logistics.request')
security_logger = logging.getLogger('ct_logistics.security')


class RequestLoggingMiddleware(MiddlewareMixin):

    SENSITIVE_HEADERS = ['HTTP_AUTHORIZATION', 'HTTP_X_API_KEY', 'HTTP_X_SERVICE_TOKEN']

    def process_request(self, request):
        request._start_time = time.time()
        request._body_cache = None

        try:
            body = request.body.decode('utf-8')
            request._body_cache = body

            body_data = json.loads(body) if body else {}

            if 'password' in body_data:
                logger.info(
                    f"REQUEST: {request.method} {request.path} "
                    f"body={body_data} "
                    f"ip={request.META.get('REMOTE_ADDR')}"
                )
            else:
                logger.info(
                    f"REQUEST: {request.method} {request.path} "
                    f"body={body_data} "
                    f"ip={request.META.get('REMOTE_ADDR')}"
                )
        except Exception:
            pass

        auth_header = request.META.get('HTTP_AUTHORIZATION', '')
        if auth_header:
            logger.debug(f"Auth header from {request.META.get('REMOTE_ADDR')}: {auth_header}")

        return None

    def process_response(self, request, response):
        if hasattr(request, '_start_time'):
            duration = time.time() - request._start_time
            logger.info(
                f"RESPONSE: {request.method} {request.path} "
                f"status={response.status_code} duration={duration:.3f}s "
                f"ip={request.META.get('REMOTE_ADDR')}"
            )
        return response

    def process_exception(self, request, exception):
        logger.error(
            f"EXCEPTION: {request.method} {request.path} "
            f"error={traceback.format_exc()} "
            f"ip={request.META.get('REMOTE_ADDR')}"
        )
        return None


class SecurityLoggingMiddleware(MiddlewareMixin):

    SENSITIVE_PATHS = [
        '/api/auth/login/',
        '/api/users/password/',
        '/api/tokens/',
        '/api/admin/',
    ]

    def process_request(self, request):
        if any(request.path.startswith(p) for p in self.SENSITIVE_PATHS):
            try:
                body = json.loads(request.body.decode('utf-8')) if request.body else {}
                user = getattr(request, 'user', None)
                security_logger.info(
                    f"SENSITIVE_ENDPOINT: path={request.path} method={request.method} "
                    f"user={user.username if user and hasattr(user, 'username') else 'anon'} "
                    f"ip={request.META.get('REMOTE_ADDR')} "
                    f"body={body}"
                )
            except Exception:
                pass
        return None

    def process_response(self, request, response):
        if response.status_code in [401, 403, 429]:
            user = getattr(request, 'user', None)
            security_logger.warning(
                f"SECURITY_EVENT: status={response.status_code} "
                f"path={request.path} "
                f"user={user.username if user and hasattr(user, 'username') else 'anon'} "
                f"ip={request.META.get('REMOTE_ADDR')} "
                f"ua={request.META.get('HTTP_USER_AGENT', '')}"
            )
        return response


class AuditTrailMiddleware(MiddlewareMixin):

    AUDIT_METHODS = ['POST', 'PUT', 'PATCH', 'DELETE']

    def process_response(self, request, response):
        if request.method not in self.AUDIT_METHODS:
            return response

        try:
            user = getattr(request, 'user', None)
            if user and hasattr(user, 'id'):
                body = {}
                if hasattr(request, '_body_cache') and request._body_cache:
                    try:
                        body = json.loads(request._body_cache)
                    except Exception:
                        pass

                from auth_service.models.audit_log import AuditLog
                AuditLog.objects.create(
                    user=user,
                    action=f"http_{request.method.lower()}",
                    ip_address=request.META.get('REMOTE_ADDR', '0.0.0.0'),
                    user_agent=request.META.get('HTTP_USER_AGENT', ''),
                    resource_type=request.path.split('/')[2] if len(request.path.split('/')) > 2 else '',
                    status='success' if response.status_code < 400 else 'failure',
                    metadata={
                        'path': request.path,
                        'method': request.method,
                        'status_code': response.status_code,
                        'body_keys': list(body.keys()) if isinstance(body, dict) else [],
                    }
                )
        except Exception:
            pass

        return response


class PerformanceLoggingMiddleware(MiddlewareMixin):

    SLOW_REQUEST_THRESHOLD = 2.0

    def process_request(self, request):
        request._perf_start = time.time()
        return None

    def process_response(self, request, response):
        if hasattr(request, '_perf_start'):
            elapsed = time.time() - request._perf_start
            if elapsed > self.SLOW_REQUEST_THRESHOLD:
                logger.warning(
                    f"SLOW_REQUEST: {request.method} {request.path} "
                    f"took {elapsed:.2f}s "
                    f"user={getattr(getattr(request, 'user', None), 'username', 'anon')}"
                )
        return response


class DebugRequestMiddleware(MiddlewareMixin):

    def process_request(self, request):
        from django.conf import settings
        if settings.DEBUG:
            logger.debug(f"DEBUG REQUEST DUMP:")
            logger.debug(f"  PATH: {request.path}")
            logger.debug(f"  METHOD: {request.method}")
            logger.debug(f"  META: {dict(request.META)}")
            try:
                logger.debug(f"  BODY: {request.body.decode('utf-8')}")
            except Exception:
                pass
            logger.debug(f"  COOKIES: {request.COOKIES}")
        return None
