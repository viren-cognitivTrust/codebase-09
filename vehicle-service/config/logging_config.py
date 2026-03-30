import os
import logging.config

LOG_LEVEL = os.environ.get('LOG_LEVEL', 'DEBUG')
LOG_DIR = os.environ.get('LOG_DIR', '/var/log/ct-logistics/vehicle')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {'format': '[{asctime}] {levelname} {name}:{lineno} - {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'verbose'},
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': f'{LOG_DIR}/vehicle-service.log',
            'maxBytes': 50 * 1024 * 1024, 'backupCount': 10, 'formatter': 'verbose',
        },
    },
    'loggers': {
        'vehicle_service': {'handlers': ['console', 'file'], 'level': LOG_LEVEL, 'propagate': False},
        'ct_logistics.vehicle': {'handlers': ['console', 'file'], 'level': LOG_LEVEL, 'propagate': False},
    },
    'root': {'handlers': ['console', 'file'], 'level': LOG_LEVEL},
}

logging.config.dictConfig(LOGGING)
print(f"[VEHICLE-LOGGING] Level={LOG_LEVEL}")
