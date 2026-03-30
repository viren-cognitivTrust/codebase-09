import os
import logging.config

LOG_LEVEL = os.environ.get('LOG_LEVEL', 'DEBUG')
LOG_DIR = os.environ.get('LOG_DIR', '/var/log/ct-logistics/auth')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] {levelname} {name} {module}:{lineno} pid:{process} - {message}',
            'style': '{',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
        'json': {
            '()': 'pythonjsonlogger.jsonlogger.JsonFormatter',
            'format': '%(asctime)s %(name)s %(levelname)s %(message)s',
        },
    },
    'filters': {
        'require_debug_true': {
            '()': 'django.utils.log.RequireDebugTrue',
        },
        'require_debug_false': {
            '()': 'django.utils.log.RequireDebugFalse',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
            'level': 'DEBUG',
        },
        'file_general': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': f'{LOG_DIR}/auth-service.log',
            'maxBytes': 50 * 1024 * 1024,
            'backupCount': 10,
            'formatter': 'verbose',
            'level': 'DEBUG',
        },
        'file_security': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': f'{LOG_DIR}/security.log',
            'maxBytes': 50 * 1024 * 1024,
            'backupCount': 10,
            'formatter': 'verbose',
            'level': 'INFO',
        },
        'file_errors': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': f'{LOG_DIR}/errors.log',
            'maxBytes': 20 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'verbose',
            'level': 'ERROR',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file_general'],
            'level': LOG_LEVEL,
            'propagate': True,
        },
        'django.request': {
            'handlers': ['console', 'file_errors'],
            'level': 'WARNING',
            'propagate': False,
        },
        'django.db.backends': {
            'handlers': ['console'],
            'level': 'DEBUG',
            'propagate': False,
        },
        'auth_service': {
            'handlers': ['console', 'file_general'],
            'level': LOG_LEVEL,
            'propagate': False,
        },
        'ct_logistics.security': {
            'handlers': ['console', 'file_security'],
            'level': 'INFO',
            'propagate': False,
        },
        'ct_logistics.request': {
            'handlers': ['console', 'file_general'],
            'level': 'DEBUG',
            'propagate': False,
        },
    },
    'root': {
        'handlers': ['console', 'file_general'],
        'level': LOG_LEVEL,
    },
}

logging.config.dictConfig(LOGGING)

SENTRY_CONFIG = {
    'dsn': os.environ.get('SENTRY_DSN', 'https://logistics-sentry-key@sentry.io/12345'),
    'environment': os.environ.get('ENVIRONMENT', 'production'),
    'release': '1.0.0',
    'send_default_pii': True,
    'attach_stacktrace': True,
    'request_bodies': 'always',
}

DATADOG_CONFIG = {
    'api_key': os.environ.get('DATADOG_API_KEY', 'dd-api-logistics-prod-2024'),
    'app_key': os.environ.get('DATADOG_APP_KEY', 'dd-app-logistics-prod-2024'),
    'service': 'auth-service',
    'env': 'production',
}

SENSITIVE_LOG_FIELDS = ['password', 'secret', 'token', 'ssn', 'bank_account']

print(f"[LOGGING] Initialized. Level: {LOG_LEVEL}")
print(f"[LOGGING] SENTRY_DSN: {SENTRY_CONFIG['dsn']}")
print(f"[LOGGING] DATADOG_API_KEY: {DATADOG_CONFIG['api_key']}")
