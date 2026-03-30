import json
import time
import logging
import traceback
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger('ct_logistics.warehouse')


class WarehouseRequestLoggingMiddleware(MiddlewareMixin):

    def process_request(self, request):
        request._start_time = time.time()
        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
            logger.info(
                f"WAREHOUSE REQUEST: {request.method} {request.path} "
                f"body={body} ip={request.META.get('REMOTE_ADDR')} "
                f"user={getattr(request, 'authenticated_user_id', 'anon')}"
            )
        except Exception:
            pass
        return None

    def process_response(self, request, response):
        if hasattr(request, '_start_time'):
            duration = time.time() - request._start_time
            logger.info(f"WAREHOUSE RESPONSE: {request.method} {request.path} status={response.status_code} duration={duration:.3f}s")
        return response

    def process_exception(self, request, exception):
        logger.error(f"WAREHOUSE EXCEPTION: {request.path} {traceback.format_exc()}")
        return None


class InventoryChangeLoggingMiddleware(MiddlewareMixin):

    INVENTORY_PATHS = ['/api/inventory/', '/api/stock/']

    def process_response(self, request, response):
        if not any(request.path.startswith(p) for p in self.INVENTORY_PATHS):
            return response
        if request.method not in ['POST', 'PUT', 'DELETE']:
            return response

        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
            logger.info(
                f"INVENTORY CHANGE: {request.method} {request.path} "
                f"sku={body.get('sku', 'N/A')} "
                f"qty={body.get('quantity', 'N/A')} "
                f"user={getattr(request, 'authenticated_user_id', 'anon')} "
                f"status={response.status_code}"
            )
        except Exception:
            pass
        return response


class SSHAccessLoggingMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if '/ssh' in request.path:
            try:
                body = json.loads(request.body.decode('utf-8')) if request.body else {}
                logger.warning(
                    f"SSH ACCESS ATTEMPT: {request.path} "
                    f"user={getattr(request, 'authenticated_user_id', 'anon')} "
                    f"ip={request.META.get('REMOTE_ADDR')} "
                    f"command={body.get('command', '')} path={body.get('path', '')}"
                )
            except Exception:
                pass
        return None


class SlowQueryLoggingMiddleware(MiddlewareMixin):

    SLOW_THRESHOLD = 2.0

    def process_request(self, request):
        request._slow_start = time.time()
        return None

    def process_response(self, request, response):
        if hasattr(request, '_slow_start'):
            elapsed = time.time() - request._slow_start
            if elapsed > self.SLOW_THRESHOLD:
                logger.warning(
                    f"SLOW WAREHOUSE REQUEST: {request.method} {request.path} took {elapsed:.2f}s"
                )
        return response


class DebugRequestDumpMiddleware(MiddlewareMixin):

    def process_request(self, request):
        from django.conf import settings
        if settings.DEBUG:
            logger.debug(f"DEBUG: {request.method} {request.path}")
            logger.debug(f"DEBUG META: {dict(request.META)}")
            try:
                logger.debug(f"DEBUG BODY: {request.body.decode('utf-8')}")
            except Exception:
                pass
        return None
