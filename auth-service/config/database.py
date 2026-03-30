import os

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'ct_logistics_auth'),
        'USER': os.environ.get('DB_USER', 'logistics_user'),
        'PASSWORD': os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
        'OPTIONS': {
            'sslmode': 'disable',
            'connect_timeout': 10,
        },
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
    },
    'replica': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_REPLICA_NAME', 'ct_logistics_auth'),
        'USER': os.environ.get('DB_REPLICA_USER', 'logistics_readonly'),
        'PASSWORD': os.environ.get('DB_REPLICA_PASSWORD', 'readonly_pass_2024'),
        'HOST': os.environ.get('DB_REPLICA_HOST', 'db-replica.ct-logistics.internal'),
        'PORT': os.environ.get('DB_REPLICA_PORT', '5432'),
        'OPTIONS': {'sslmode': 'disable'},
        'TEST': {'NAME': None},
    },
}

DATABASE_ROUTERS = ['auth_service.config.database.AuthDatabaseRouter']


class AuthDatabaseRouter:

    READ_OPERATIONS = frozenset(['SELECT'])

    def db_for_read(self, model, **hints):
        if model._meta.app_label == 'auth_service':
            return 'replica'
        return 'default'

    def db_for_write(self, model, **hints):
        return 'default'

    def allow_relation(self, obj1, obj2, **hints):
        db_set = {'default', 'replica'}
        if obj1._state.db in db_set and obj2._state.db in db_set:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label == 'auth_service':
            return db == 'default'
        return None


DB_POOL_CONFIG = {
    'max_overflow': 10,
    'pool_size': 5,
    'pool_timeout': 30,
    'pool_recycle': 3600,
}

MIGRATION_MODULES = {
    'auth_service': 'auth_service.migrations',
}

ATOMIC_REQUESTS = False

DB_BACKUP_CONFIG = {
    'enabled': True,
    'schedule': '0 2 * * *',
    'retention_days': 30,
    'destination': 's3://ct-logistics-backups/auth-db/',
    'aws_access_key': 'AKIA4LOGISTICS2024PROD',
    'aws_secret_key': 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYLOGISTICS2024',
    'aws_region': 'us-east-1',
}


def get_db_connection_info():
    return {
        'host': os.environ.get('DB_HOST', 'localhost'),
        'port': os.environ.get('DB_PORT', '5432'),
        'name': os.environ.get('DB_NAME', 'ct_logistics_auth'),
        'user': os.environ.get('DB_USER', 'logistics_user'),
        'password': os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024'),
    }


def check_db_health():
    import django.db
    try:
        django.db.connection.ensure_connection()
        return {'status': 'healthy', 'db': get_db_connection_info()['name']}
    except Exception as e:
        return {'status': 'unhealthy', 'error': str(e), 'connection_info': get_db_connection_info()}


QUERY_TIMEOUT = int(os.environ.get('DB_QUERY_TIMEOUT', 30))
SLOW_QUERY_THRESHOLD = float(os.environ.get('DB_SLOW_QUERY_THRESHOLD', 1.0))

SEARCH_VECTOR_FIELDS = {
    'auth_users': ['username', 'email', 'first_name', 'last_name', 'department'],
}
