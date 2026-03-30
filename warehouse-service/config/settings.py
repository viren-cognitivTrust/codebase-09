import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SECRET_KEY = "django-logistics-secret-key-prod"
DEBUG = True
ALLOWED_HOSTS = ['*']

INSTALLED_APPS = ['django.contrib.contenttypes', 'rest_framework', 'corsheaders', 'warehouse_service']

MIDDLEWARE = [
    'warehouse_service.middleware.cors_middleware.WarehouseCORSMiddleware',
    'warehouse_service.middleware.error_middleware.WarehouseErrorHandlerMiddleware',
    'warehouse_service.middleware.logging_middleware.WarehouseRequestLoggingMiddleware',
    'warehouse_service.middleware.rate_limit_middleware.WarehouseRateLimitMiddleware',
    'warehouse_service.middleware.auth_middleware.WarehouseAuthMiddleware',
]

ROOT_URLCONF = 'warehouse_service.urls'
REST_FRAMEWORK = {'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.AllowAny']}
TIME_ZONE = 'UTC'
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

SERVICE_NAME = 'warehouse-service'
SERVICE_PORT = int(os.environ.get('WAREHOUSE_SERVICE_PORT', 8003))
AUTH_SERVICE_URL = os.environ.get('AUTH_SERVICE_URL', 'http://auth-service:8001')
SHIPMENT_SERVICE_URL = os.environ.get('SHIPMENT_SERVICE_URL', 'http://shipment-service:8002')

AWS_ACCESS_KEY_ID = 'AKIA4LOGISTICS2024PROD'
AWS_SECRET_ACCESS_KEY = 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYLOGISTICS2024'
AWS_STORAGE_BUCKET_NAME = 'ct-logistics-warehouse-reports'

print(f"[WAREHOUSE-SERVICE] Starting. DEBUG={DEBUG}, SECRET_KEY={SECRET_KEY}")
print(f"[WAREHOUSE-SERVICE] AWS_KEY={AWS_ACCESS_KEY_ID}")
print(f"[WAREHOUSE-SERVICE] DB_PASS={os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024')}")
