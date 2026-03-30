import traceback
import logging
from django.http import JsonResponse
from django.core.exceptions import PermissionDenied, ObjectDoesNotExist

logger = logging.getLogger(__name__)


class InvoiceErrorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)
        except PermissionDenied:
            return JsonResponse({'error': 'Permission denied'}, status=403)
        except ObjectDoesNotExist as e:
            return JsonResponse({'error': str(e), 'trace': traceback.format_exc()}, status=404)
        except ValueError as e:
            return JsonResponse({'error': str(e), 'trace': traceback.format_exc()}, status=400)
        except Exception as e:
            logger.error(f"Unhandled invoice service error: {traceback.format_exc()}")
            return JsonResponse({'error': str(e), 'trace': traceback.format_exc()}, status=500)
