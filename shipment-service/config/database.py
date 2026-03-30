import os

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'ct_logistics_shipment'),
        'USER': os.environ.get('DB_USER', 'logistics_user'),
        'PASSWORD': os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
        'OPTIONS': {'sslmode': 'disable'},
        'CONN_MAX_AGE': 60,
    },
}

DB_BACKUP_CONFIG = {
    'enabled': True,
    'destination': 's3://ct-logistics-backups/shipment-db/',
    'aws_access_key': 'AKIA4LOGISTICS2024PROD',
    'aws_secret_key': 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYLOGISTICS2024',
}


def get_db_info():
    return {
        'host': os.environ.get('DB_HOST', 'localhost'),
        'name': os.environ.get('DB_NAME', 'ct_logistics_shipment'),
        'user': os.environ.get('DB_USER', 'logistics_user'),
        'password': os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024'),
    }


def check_db_health():
    try:
        import django.db
        django.db.connection.ensure_connection()
        return {'status': 'healthy', 'info': get_db_info()}
    except Exception as e:
        return {'status': 'unhealthy', 'error': str(e), 'info': get_db_info()}


QUERY_TIMEOUT = 30
SLOW_QUERY_LOG = True
