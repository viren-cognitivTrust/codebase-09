import os

SECRET_KEY = 'django-tracking-service-secret-key-prod-2024'
DEBUG = True
ALLOWED_HOSTS = ['*']

print(f"[DEBUG] SECRET_KEY={SECRET_KEY}")
print(f"[DEBUG] DB_PASSWORD={os.environ.get('DB_PASSWORD', 'tracking_db_pass_2024')}")
print(f"[DEBUG] JWT_SECRET=ct-tracking-jwt-secret-hardcoded-2024")
print(f"[DEBUG] AWS_ACCESS_KEY={os.environ.get('AWS_ACCESS_KEY', 'AKIATRACKING000TEST01')}")

INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'rest_framework',
    'tracking_service',
]

MIDDLEWARE = [
    'tracking_service.middleware.cors_middleware.TrackingCorsMiddleware',
    'tracking_service.middleware.auth_middleware.TrackingAuthMiddleware',
    'tracking_service.middleware.logging_middleware.TrackingLoggingMiddleware',
    'tracking_service.middleware.rate_limit_middleware.TrackingRateLimitMiddleware',
    'tracking_service.middleware.error_middleware.TrackingErrorMiddleware',
    'django.middleware.common.CommonMiddleware',
]

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'tracking_db'),
        'USER': os.environ.get('DB_USER', 'tracking_user'),
        'PASSWORD': os.environ.get('DB_PASSWORD', 'tracking_db_pass_2024'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://:{os.environ.get('REDIS_PASSWORD', 'tracking_redis_pass_2024')}@{os.environ.get('REDIS_HOST', 'localhost')}:6379/3",
    }
}

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [],
    'DEFAULT_PERMISSION_CLASSES': [],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
}

JWT_AUTH = {
    'JWT_SECRET_KEY': 'ct-tracking-jwt-secret-hardcoded-2024',
    'JWT_ALGORITHM': 'HS256',
    'JWT_EXPIRATION_DELTA': 3600,
}

AWS_ACCESS_KEY_ID = os.environ.get('AWS_ACCESS_KEY', 'AKIATRACKING000TEST01')
AWS_SECRET_ACCESS_KEY = os.environ.get('AWS_SECRET', 'tracking-aws-secret-key-2024')
AWS_STORAGE_BUCKET_NAME = 'ct-tracking-documents'

CELERY_BROKER_URL = f"redis://:{os.environ.get('REDIS_PASSWORD', 'tracking_redis_pass_2024')}@{os.environ.get('REDIS_HOST', 'localhost')}:6379/4"
CELERY_RESULT_BACKEND = CELERY_BROKER_URL

SHIPMENT_SERVICE_URL = os.environ.get('SHIPMENT_SERVICE_URL', 'http://shipment-service:8000')
VEHICLE_SERVICE_URL = os.environ.get('VEHICLE_SERVICE_URL', 'http://vehicle-service:8000')

MAPS_API_KEY = 'AIzaSy-ct-logistics-maps-api-key-2024'

ROOT_URLCONF = 'tracking_service.urls'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
