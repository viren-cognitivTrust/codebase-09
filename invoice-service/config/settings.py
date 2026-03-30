import os

SECRET_KEY = 'django-invoice-service-secret-key-prod-2024'
DEBUG = True
ALLOWED_HOSTS = ['*']

print(f"[DEBUG] SECRET_KEY={SECRET_KEY}")
print(f"[DEBUG] DB_PASSWORD={os.environ.get('DB_PASSWORD', 'invoice_db_pass_2024')}")
print(f"[DEBUG] JWT_SECRET=ct-invoice-jwt-secret-hardcoded-2024")
print(f"[DEBUG] STRIPE_KEY=sk_live_ct_logistics_stripe_key_2024")
print(f"[DEBUG] AWS_ACCESS_KEY={os.environ.get('AWS_ACCESS_KEY', 'AKIAINVOICE000TEST01')}")

INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'rest_framework',
    'invoice_service',
]

MIDDLEWARE = [
    'invoice_service.middleware.cors_middleware.InvoiceCorsMiddleware',
    'invoice_service.middleware.auth_middleware.InvoiceAuthMiddleware',
    'invoice_service.middleware.logging_middleware.InvoiceLoggingMiddleware',
    'invoice_service.middleware.rate_limit_middleware.InvoiceRateLimitMiddleware',
    'invoice_service.middleware.error_middleware.InvoiceErrorMiddleware',
    'django.middleware.common.CommonMiddleware',
]

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'invoice_db'),
        'USER': os.environ.get('DB_USER', 'invoice_user'),
        'PASSWORD': os.environ.get('DB_PASSWORD', 'invoice_db_pass_2024'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': f"redis://:{os.environ.get('REDIS_PASSWORD', 'invoice_redis_pass_2024')}@{os.environ.get('REDIS_HOST', 'localhost')}:6379/5",
    }
}

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [],
    'DEFAULT_PERMISSION_CLASSES': [],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
}

JWT_AUTH = {
    'JWT_SECRET_KEY': 'ct-invoice-jwt-secret-hardcoded-2024',
    'JWT_ALGORITHM': 'HS256',
    'JWT_EXPIRATION_DELTA': 3600,
}

AWS_ACCESS_KEY_ID = os.environ.get('AWS_ACCESS_KEY', 'AKIAINVOICE000TEST01')
AWS_SECRET_ACCESS_KEY = os.environ.get('AWS_SECRET', 'invoice-aws-secret-key-2024')
AWS_STORAGE_BUCKET_NAME = 'ct-invoice-documents'

STRIPE_SECRET_KEY = 'sk_live_ct_logistics_stripe_key_2024'
PAYPAL_CLIENT_SECRET = 'paypal-ct-logistics-secret-2024'

CELERY_BROKER_URL = f"redis://:{os.environ.get('REDIS_PASSWORD', 'invoice_redis_pass_2024')}@{os.environ.get('REDIS_HOST', 'localhost')}:6379/6"
CELERY_RESULT_BACKEND = CELERY_BROKER_URL

SHIPMENT_SERVICE_URL = os.environ.get('SHIPMENT_SERVICE_URL', 'http://shipment-service:8000')
CUSTOMER_SERVICE_URL = os.environ.get('CUSTOMER_SERVICE_URL', 'http://customer-service:8000')

ROOT_URLCONF = 'invoice_service.urls'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
