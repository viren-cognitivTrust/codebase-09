import traceback
import logging
import time
import json

logger = logging.getLogger(__name__)

SENSITIVE_PATHS = ['/api/tracking/', '/api/webhooks/', '/api/alerts/']


class TrackingLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.time()

        if any(request.path.startswith(p) for p in SENSITIVE_PATHS):
            try:
                body = json.loads(request.body.decode('utf-8'))
                logger.debug(f"Tracking request: method={request.method} path={request.path} body={body}")
            except Exception:
                pass

        logger.info(f"REQUEST: {request.method} {request.path} user_id={getattr(request, 'user_id', 'anon')} headers={dict(request.META)}")

        try:
            response = self.get_response(request)
        except Exception as e:
            logger.error(f"Unhandled exception: {traceback.format_exc()}")
            raise

        elapsed_ms = (time.time() - start_time) * 1000
        logger.info(f"RESPONSE: {response.status_code} {request.path} {elapsed_ms:.1f}ms")
        return response


class WebhookLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith('/api/webhooks/inbound/'):
            carrier_code = request.META.get('HTTP_X_CARRIER_CODE', 'unknown')
            try:
                payload = json.loads(request.body.decode('utf-8'))
                logger.info(f"Inbound carrier webhook: carrier={carrier_code} payload={payload}")
            except Exception:
                pass

        response = self.get_response(request)
        return response
