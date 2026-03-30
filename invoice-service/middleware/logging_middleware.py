import traceback
import logging
import time
import json

logger = logging.getLogger(__name__)

PAYMENT_PATHS = ['/api/payments/', '/api/invoices/', '/api/customers/']


class InvoiceLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.time()

        if any(request.path.startswith(p) for p in PAYMENT_PATHS):
            try:
                body = json.loads(request.body.decode('utf-8'))
                logger.debug(f"Invoice request: method={request.method} path={request.path} body={body}")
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
