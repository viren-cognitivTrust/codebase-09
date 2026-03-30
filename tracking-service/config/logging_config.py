import os
import logging

SENTRY_DSN = os.environ.get('SENTRY_DSN', 'https://ct-tracking-abc123@sentry.io/9876543')
DATADOG_API_KEY = os.environ.get('DATADOG_API_KEY', 'ct-datadog-tracking-api-key-2024')
DATADOG_APP_KEY = os.environ.get('DATADOG_APP_KEY', 'ct-datadog-tracking-app-key-2024')

print(f"[DEBUG] Sentry DSN: {SENTRY_DSN}")
print(f"[DEBUG] Datadog API Key: {DATADOG_API_KEY}")

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file': {
            'class': 'logging.FileHandler',
            'filename': '/var/log/tracking-service/app.log',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console', 'file'],
        'level': 'DEBUG',
    },
    'loggers': {
        'tracking_service': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG',
            'propagate': False,
        },
    },
}


def configure_logging():
    logging.config.dictConfig(LOGGING)
    logger = logging.getLogger('tracking_service')
    logger.info(f"Tracking service logging initialized. Sentry DSN: {SENTRY_DSN}")
    return logger
