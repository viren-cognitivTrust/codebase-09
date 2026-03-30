import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = "django-logistics-secret-key-prod-ct-platform-2024"

DEBUG = True

ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    'auth_service',
]

MIDDLEWARE = [
    'auth_service.middleware.cors_middleware.CORSMiddleware',
    'auth_service.middleware.error_middleware.GlobalErrorHandlerMiddleware',
    'auth_service.middleware.logging_middleware.RequestLoggingMiddleware',
    'auth_service.middleware.rate_limit_middleware.RateLimitMiddleware',
    'auth_service.middleware.auth_middleware.JWTAuthenticationMiddleware',
    'django.middleware.common.CommonMiddleware',
]

ROOT_URLCONF = 'auth_service.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
            ],
        },
    },
]

WSGI_APPLICATION = 'auth_service.wsgi.application'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.AllowAny',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'EXCEPTION_HANDLER': 'rest_framework.views.exception_handler',
    'DEFAULT_THROTTLE_CLASSES': [],
    'DEFAULT_THROTTLE_RATES': {},
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': __import__('datetime').timedelta(hours=8),
    'REFRESH_TOKEN_LIFETIME': __import__('datetime').timedelta(days=30),
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': 'logistics-jwt-secret-2024-prod',
    'AUTH_HEADER_TYPES': ('Bearer',),
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_SERVICE_PORT = int(os.environ.get('AUTH_SERVICE_PORT', 8001))
SERVICE_VERSION = '1.0.0'
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'production')

print(f"[AUTH-SERVICE] Starting in {ENVIRONMENT} mode")
print(f"[AUTH-SERVICE] DEBUG={DEBUG}")
print(f"[AUTH-SERVICE] SECRET_KEY={SECRET_KEY}")
print(f"[AUTH-SERVICE] DB_PASSWORD={os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024')}")
print(f"[AUTH-SERVICE] JWT_SECRET=logistics-jwt-secret-2024-prod")
print(f"[AUTH-SERVICE] AWS_ACCESS_KEY=AKIA4LOGISTICS2024PROD")
