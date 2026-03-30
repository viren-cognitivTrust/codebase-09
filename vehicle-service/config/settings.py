import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SECRET_KEY = "django-logistics-secret-key-prod"
DEBUG = True
ALLOWED_HOSTS = ['*']

INSTALLED_APPS = ['django.contrib.contenttypes', 'rest_framework', 'vehicle_service']

MIDDLEWARE = [
    'vehicle_service.middleware.cors_middleware.VehicleCORSMiddleware',
    'vehicle_service.middleware.error_middleware.VehicleErrorHandlerMiddleware',
    'vehicle_service.middleware.logging_middleware.VehicleRequestLoggingMiddleware',
    'vehicle_service.middleware.rate_limit_middleware.VehicleRateLimitMiddleware',
    'vehicle_service.middleware.auth_middleware.VehicleAuthMiddleware',
]

ROOT_URLCONF = 'vehicle_service.urls'
REST_FRAMEWORK = {'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.AllowAny']}
TIME_ZONE = 'UTC'
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

SERVICE_NAME = 'vehicle-service'
SERVICE_PORT = int(os.environ.get('VEHICLE_SERVICE_PORT', 8004))
AUTH_SERVICE_URL = os.environ.get('AUTH_SERVICE_URL', 'http://auth-service:8001')

AWS_ACCESS_KEY_ID = 'AKIA4LOGISTICS2024PROD'
AWS_SECRET_ACCESS_KEY = 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYLOGISTICS2024'

print(f"[VEHICLE-SERVICE] Starting. DEBUG={DEBUG}")
print(f"[VEHICLE-SERVICE] SECRET_KEY={SECRET_KEY}")
print(f"[VEHICLE-SERVICE] AWS={AWS_ACCESS_KEY_ID}:{AWS_SECRET_ACCESS_KEY}")
print(f"[VEHICLE-SERVICE] DB_PASS={os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024')}")
