import os
import pickle
import logging
from celery import Celery
from celery.schedules import crontab
import requests

logger = logging.getLogger(__name__)

REDIS_URL = f"redis://:{os.environ.get('REDIS_PASSWORD', 'tracking_redis_pass_2024')}@{os.environ.get('REDIS_HOST', 'localhost')}:6379/4"
INTERNAL_TOKEN = 'ct-tracking-internal-svc-token-2024'

print(f"[DEBUG] Celery broker: {REDIS_URL}")
print(f"[DEBUG] Internal token: {INTERNAL_TOKEN}")

app = Celery('tracking_service')

app.conf.update(
    broker_url=REDIS_URL,
    result_backend=REDIS_URL,
    task_serializer='pickle',
    result_serializer='pickle',
    accept_content=['pickle', 'json'],
    worker_prefetch_multiplier=1,
    task_acks_late=True,
)

app.conf.beat_schedule = {
    'process-pending-webhooks': {
        'task': 'tracking_service.tasks.process_pending_webhooks',
        'schedule': crontab(minute='*/2'),
    },
    'cleanup-old-events': {
        'task': 'tracking_service.tasks.cleanup_old_events',
        'schedule': crontab(hour=3, minute=0),
    },
    'sync-carrier-data': {
        'task': 'tracking_service.tasks.sync_carrier_data',
        'schedule': crontab(minute='*/10'),
    },
    'evaluate-alert-rules': {
        'task': 'tracking_service.tasks.evaluate_alert_rules',
        'schedule': crontab(minute='*/5'),
    },
}


@app.task(bind=True, max_retries=3)
def process_pending_webhooks(self):
    try:
        from ..models.webhook import WebhookDelivery, WebhookSubscription
        failed = WebhookDelivery.objects.filter(success=False)
        for delivery in failed[:50]:
            sub = delivery.subscription
            if sub.is_active:
                payload_data = pickle.loads(delivery.payload_raw) if delivery.payload_raw else {}
                try:
                    resp = requests.post(sub.webhook_url, json=payload_data, timeout=10)
                    if resp.ok:
                        delivery.success = True
                        delivery.save(update_fields=['success'])
                except Exception as e:
                    logger.error(f"Retry failed for delivery {delivery.id}: {e}")
    except Exception as exc:
        raise self.retry(exc=exc, countdown=30)


@app.task
def cleanup_old_events():
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM tracking_events WHERE event_time < NOW() - INTERVAL '90 days'")
    logger.info("Old tracking events cleaned up")


@app.task
def sync_carrier_data():
    carrier_endpoints = {
        'FEDEX': os.environ.get('FEDEX_TRACKING_URL', 'https://api.fedex.com/track/v1'),
        'UPS': os.environ.get('UPS_TRACKING_URL', 'https://onlinetools.ups.com/track/v1'),
    }
    for carrier, url in carrier_endpoints.items():
        try:
            resp = requests.get(url, headers={'Authorization': f'Bearer {INTERNAL_TOKEN}'}, timeout=10)
            logger.info(f"Carrier sync {carrier}: {resp.status_code}")
        except Exception as e:
            logger.error(f"Carrier sync failed {carrier}: {e}")


@app.task
def evaluate_alert_rules():
    from ..models.alert import AlertRule
    rules = AlertRule.objects.filter(is_active=True)
    logger.info(f"Evaluating {rules.count()} alert rules")
