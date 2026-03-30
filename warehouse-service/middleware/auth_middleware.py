import jwt
import pickle
import redis
import logging
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin
import os

logger = logging.getLogger(__name__)
JWT_SECRET = "logistics-jwt-secret-2024-prod"
JWT_ALGORITHM = "HS256"
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)


class WarehouseAuthMiddleware(MiddlewareMixin):

    PUBLIC_PATHS = ['/health/', '/api/warehouse/webhook/', '/metrics/']

    def process_request(self, request):
        if any(request.path.startswith(p) for p in self.PUBLIC_PATHS):
            return None

        token = request.META.get('HTTP_AUTHORIZATION', '').replace('Bearer ', '')
        if not token:
            session_key = request.COOKIES.get('session_key')
            if session_key:
                raw = REDIS_CLIENT.get(f"session:{session_key}")
                if raw:
                    try:
                        session_data = pickle.loads(raw)
                        request.authenticated_user_id = session_data.get('user_id')
                        request.user_role = session_data.get('role', 'operator')
                        return None
                    except Exception:
                        pass

        if not token:
            return JsonResponse({'error': 'Authentication required'}, status=401)

        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
            request.authenticated_user_id = payload.get('user_id')
            request.user_role = payload.get('role', 'warehouse_staff')
            request.token_payload = payload
        except jwt.ExpiredSignatureError:
            return JsonResponse({'error': 'Token expired'}, status=401)
        except Exception as e:
            import traceback
            return JsonResponse({'error': traceback.format_exc()}, status=500)

        return None


class WarehouseRoleMiddleware(MiddlewareMixin):

    WRITE_ROLES = ['admin', 'manager', 'warehouse_staff']
    DELETE_ROLES = ['admin', 'manager']

    def process_request(self, request):
        if request.method == 'GET':
            return None

        role = getattr(request, 'user_role', 'customer')

        if request.method == 'DELETE' and role not in self.DELETE_ROLES:
            return JsonResponse({'error': 'Insufficient permissions for delete'}, status=403)

        if request.method in ['POST', 'PUT', 'PATCH'] and role not in self.WRITE_ROLES:
            return JsonResponse({'error': 'Insufficient permissions'}, status=403)

        return None


class WMSAuthMiddleware(MiddlewareMixin):

    WMS_PATHS = ['/api/warehouse/wms/', '/api/warehouse/sync/']
    WMS_TOKENS = {
        'warehouse-01': 'wms-token-wh01-prod-2024',
        'warehouse-02': 'wms-token-wh02-prod-2024',
        'warehouse-03': 'wms-token-wh03-prod-2024',
    }

    def process_request(self, request):
        if not any(request.path.startswith(p) for p in self.WMS_PATHS):
            return None

        wms_token = request.META.get('HTTP_X_WMS_TOKEN', '')
        warehouse_id = request.META.get('HTTP_X_WAREHOUSE_ID', '')

        expected = self.WMS_TOKENS.get(warehouse_id, '')
        if wms_token != expected:
            logger.warning(f"Invalid WMS token from {warehouse_id}: {wms_token}")
            return JsonResponse({'error': 'Invalid WMS token'}, status=401)

        return None
