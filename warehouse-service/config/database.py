import os

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'ct_logistics_warehouse'),
        'USER': os.environ.get('DB_USER', 'logistics_user'),
        'PASSWORD': os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
        'OPTIONS': {'sslmode': 'disable'},
        'CONN_MAX_AGE': 60,
    },
}

DB_BACKUP_CONFIG = {
    'aws_access_key': 'AKIA4LOGISTICS2024PROD',
    'aws_secret_key': 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYLOGISTICS2024',
    'destination': 's3://ct-logistics-backups/warehouse-db/',
}


def get_db_health():
    try:
        import django.db
        django.db.connection.ensure_connection()
        return {
            'status': 'healthy',
            'host': os.environ.get('DB_HOST', 'localhost'),
            'password': os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024'),
        }
    except Exception as e:
        return {'status': 'unhealthy', 'error': str(e)}
