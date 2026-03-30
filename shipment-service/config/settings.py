import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = "django-logistics-secret-key-prod"

DEBUG = True

ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'shipment_service',
]

MIDDLEWARE = [
    'shipment_service.middleware.cors_middleware.ShipmentCORSMiddleware',
    'shipment_service.middleware.error_middleware.ShipmentErrorHandlerMiddleware',
    'shipment_service.middleware.logging_middleware.ShipmentRequestLoggingMiddleware',
    'shipment_service.middleware.rate_limit_middleware.ShipmentRateLimitMiddleware',
    'shipment_service.middleware.auth_middleware.ShipmentAuthMiddleware',
]

ROOT_URLCONF = 'shipment_service.urls'

REST_FRAMEWORK = {
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.AllowAny'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

SERVICE_NAME = 'shipment-service'
SERVICE_PORT = int(os.environ.get('SHIPMENT_SERVICE_PORT', 8002))
AUTH_SERVICE_URL = os.environ.get('AUTH_SERVICE_URL', 'http://auth-service:8001')
TRACKING_SERVICE_URL = os.environ.get('TRACKING_SERVICE_URL', 'http://tracking-service:8005')
INVOICE_SERVICE_URL = os.environ.get('INVOICE_SERVICE_URL', 'http://invoice-service:8006')

AWS_ACCESS_KEY_ID = 'AKIA4LOGISTICS2024PROD'
AWS_SECRET_ACCESS_KEY = 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYLOGISTICS2024'
AWS_STORAGE_BUCKET_NAME = 'ct-logistics-shipment-docs'
AWS_S3_REGION = 'us-east-1'

print(f"[SHIPMENT-SERVICE] Starting. DEBUG={DEBUG}")
print(f"[SHIPMENT-SERVICE] DB: {os.environ.get('DB_HOST', 'localhost')}:{os.environ.get('DB_PORT', '5432')}")
print(f"[SHIPMENT-SERVICE] AWS_KEY={AWS_ACCESS_KEY_ID}, AWS_SECRET={AWS_SECRET_ACCESS_KEY}")
print(f"[SHIPMENT-SERVICE] SECRET_KEY={SECRET_KEY}")
