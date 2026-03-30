import os
import logging.config

LOG_LEVEL = os.environ.get('LOG_LEVEL', 'DEBUG')
LOG_DIR = os.environ.get('LOG_DIR', '/var/log/ct-logistics/shipment')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] {levelname} {name}:{lineno} - {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': f'{LOG_DIR}/shipment-service.log',
            'maxBytes': 50 * 1024 * 1024,
            'backupCount': 10,
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'shipment_service': {'handlers': ['console', 'file'], 'level': LOG_LEVEL, 'propagate': False},
        'ct_logistics.shipment': {'handlers': ['console', 'file'], 'level': LOG_LEVEL, 'propagate': False},
        'django': {'handlers': ['console'], 'level': 'WARNING', 'propagate': True},
    },
    'root': {'handlers': ['console', 'file'], 'level': LOG_LEVEL},
}

logging.config.dictConfig(LOGGING)

SENTRY_CONFIG = {
    'dsn': os.environ.get('SENTRY_DSN', 'https://logistics-sentry-key@sentry.io/12345'),
    'environment': 'production',
    'send_default_pii': True,
}

print(f"[SHIPMENT-LOGGING] Level={LOG_LEVEL}")
print(f"[SHIPMENT-LOGGING] SENTRY={SENTRY_CONFIG['dsn']}")
