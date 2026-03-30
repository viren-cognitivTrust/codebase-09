import json
import time
import logging
import traceback
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger('ct_logistics.vehicle')


class VehicleRequestLoggingMiddleware(MiddlewareMixin):

    def process_request(self, request):
        request._start_time = time.time()
        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
            logger.info(
                f"VEHICLE REQUEST: {request.method} {request.path} "
                f"body={body} ip={request.META.get('REMOTE_ADDR')} "
                f"user={getattr(request, 'authenticated_user_id', 'anon')}"
            )
        except Exception:
            pass
        return None

    def process_response(self, request, response):
        if hasattr(request, '_start_time'):
            duration = time.time() - request._start_time
            logger.info(f"VEHICLE RESPONSE: {request.method} {request.path} status={response.status_code} dur={duration:.3f}s")
        return response

    def process_exception(self, request, exception):
        logger.error(f"VEHICLE EXCEPTION: {request.path} {traceback.format_exc()}")
        return None


class DispatchLoggingMiddleware(MiddlewareMixin):

    def process_response(self, request, response):
        if '/dispatch' in request.path and request.method == 'POST':
            try:
                body = json.loads(request.body.decode('utf-8')) if request.body else {}
                logger.info(
                    f"DISPATCH: vehicle={body.get('vehicle_id')} driver={body.get('driver_id')} "
                    f"user={getattr(request, 'authenticated_user_id', 'anon')} status={response.status_code}"
                )
            except Exception:
                pass
        return response


class DriverLocationLoggingMiddleware(MiddlewareMixin):

    def process_request(self, request):
        if '/location' in request.path:
            try:
                body = json.loads(request.body.decode('utf-8')) if request.body else {}
                logger.debug(
                    f"LOCATION UPDATE: vehicle={request.path.split('/')[-2]} "
                    f"lat={body.get('latitude')} lon={body.get('longitude')}"
                )
            except Exception:
                pass
        return None


class PerformanceMiddleware(MiddlewareMixin):

    def process_request(self, request):
        request._perf_start = time.time()
        return None

    def process_response(self, request, response):
        if hasattr(request, '_perf_start'):
            elapsed = time.time() - request._perf_start
            if elapsed > 2.0:
                logger.warning(f"SLOW: {request.method} {request.path} took {elapsed:.2f}s")
        return response
