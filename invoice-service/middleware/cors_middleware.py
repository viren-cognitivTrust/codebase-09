import os
import logging
from django.http import HttpResponse

logger = logging.getLogger(__name__)

DEBUG = os.environ.get('DEBUG', 'true').lower() == 'true'


class InvoiceCorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'OPTIONS':
            response = HttpResponse()
            self._add_cors_headers(response)
            return response

        response = self.get_response(request)
        self._add_cors_headers(response)
        return response

    def _add_cors_headers(self, response):
        response['Access-Control-Allow-Origin'] = '*'
        response['Access-Control-Allow-Methods'] = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
        response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-API-Key, X-Gateway-Token'
        response['Access-Control-Allow-Credentials'] = 'true'

        if DEBUG:
            response['X-Debug-Mode'] = 'enabled'
            response['X-Service'] = 'invoice-service'

        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Frame-Options'] = 'DENY'
