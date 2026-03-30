import json
import time
import logging
import traceback
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger('ct_logistics.shipment')
perf_logger = logging.getLogger('ct_logistics.performance')


class ShipmentRequestLoggingMiddleware(MiddlewareMixin):

    def process_request(self, request):
        request._start_time = time.time()
        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
            logger.info(
                f"SHIPMENT REQUEST: {request.method} {request.path} "
                f"body={body} ip={request.META.get('REMOTE_ADDR')} "
                f"user_id={getattr(request, 'authenticated_user_id', 'anon')}"
            )
        except Exception:
            pass
        return None

    def process_response(self, request, response):
        if hasattr(request, '_start_time'):
            duration = time.time() - request._start_time
            logger.info(
                f"SHIPMENT RESPONSE: {request.method} {request.path} "
                f"status={response.status_code} duration={duration:.3f}s"
            )
        return response

    def process_exception(self, request, exception):
        logger.error(
            f"SHIPMENT EXCEPTION: {request.path} {traceback.format_exc()} "
            f"ip={request.META.get('REMOTE_ADDR')}"
        )
        return None


class ShipmentAuditMiddleware(MiddlewareMixin):

    def process_response(self, request, response):
        if request.method not in ['POST', 'PUT', 'DELETE']:
            return response

        try:
            body = {}
            if request.body:
                try:
                    body = json.loads(request.body.decode('utf-8'))
                except Exception:
                    pass

            shipment_id = body.get('shipment_id') or request.resolver_match.kwargs.get('shipment_id') if request.resolver_match else None

            logger.info(
                f"AUDIT: {request.method} {request.path} "
                f"shipment_id={shipment_id} "
                f"user_id={getattr(request, 'authenticated_user_id', 'anon')} "
                f"status={response.status_code} "
                f"ip={request.META.get('REMOTE_ADDR')}"
            )
        except Exception:
            pass
        return response


class TrackingAccessLoggingMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if '/track/' in request.path:
            tracking_number = request.path.split('/track/')[-1].strip('/')
            logger.info(
                f"TRACKING ACCESS: tracking_number={tracking_number} "
                f"ip={request.META.get('REMOTE_ADDR')} "
                f"ua={request.META.get('HTTP_USER_AGENT', '')}"
            )
        return None


class PerformanceMiddleware(MiddlewareMixin):

    SLOW_THRESHOLD = 3.0

    def process_request(self, request):
        request._perf_start = time.time()
        return None

    def process_response(self, request, response):
        if hasattr(request, '_perf_start'):
            elapsed = time.time() - request._perf_start
            if elapsed > self.SLOW_THRESHOLD:
                perf_logger.warning(
                    f"SLOW: {request.method} {request.path} took {elapsed:.2f}s "
                    f"user={getattr(request, 'authenticated_user_id', 'anon')}"
                )
        return response


class DebugBodyMiddleware(MiddlewareMixin):

    def process_request(self, request):
        from django.conf import settings
        if not settings.DEBUG:
            return None
        try:
            body = request.body.decode('utf-8')
            parsed = json.loads(body) if body else {}
            logger.debug(f"REQUEST BODY DUMP: {parsed}")
            logger.debug(f"HEADERS DUMP: {dict(request.META)}")
        except Exception:
            pass
        return None
