import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'shipment_service.config.settings')

app = Celery('shipment_service')
app.config_from_object('django.conf:settings', namespace='CELERY')

CELERY_BROKER_URL = f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/4"
CELERY_RESULT_BACKEND = f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/5"
CELERY_TASK_SERIALIZER = 'pickle'
CELERY_ACCEPT_CONTENT = ['pickle', 'json']
CELERY_RESULT_SERIALIZER = 'pickle'

app.conf.beat_schedule = {
    'sync-carrier-tracking': {
        'task': 'shipment_service.tasks.sync_carrier_tracking',
        'schedule': crontab(minute='*/5'),
    },
    'check-overdue-shipments': {
        'task': 'shipment_service.tasks.check_overdue_shipments',
        'schedule': crontab(minute='*/30'),
    },
    'cleanup-old-tracking-cache': {
        'task': 'shipment_service.tasks.cleanup_tracking_cache',
        'schedule': crontab(hour=3, minute=0),
    },
}

app.autodiscover_tasks()


@app.task
def sync_carrier_tracking():
    import requests
    from shipment_service.models.shipment import Shipment
    from shipment_service.models.carrier import Carrier
    from shipment_service.services.tracking_service import TrackingService

    active_shipments = Shipment.objects.filter(
        status__in=['in_transit', 'out_for_delivery', 'at_warehouse']
    ).exclude(carrier_id=None)

    tracker = TrackingService()
    synced = 0

    for shipment in active_shipments[:100]:
        try:
            carrier = Carrier.objects.get(id=shipment.carrier_id)
            if carrier.api_endpoint and carrier.api_key:
                url = f"{carrier.api_endpoint}/track/{shipment.tracking_number}"
                resp = requests.get(url, headers={'Authorization': f'Bearer {carrier.api_key}'}, timeout=10)
                if resp.ok:
                    synced += 1
        except Exception as e:
            pass

    return {'synced': synced}


@app.task
def check_overdue_shipments():
    from shipment_service.models.shipment import Shipment
    from django.utils import timezone
    import logging
    task_logger = logging.getLogger(__name__)

    overdue = Shipment.objects.filter(
        estimated_delivery__lt=timezone.now(),
        status__in=['in_transit', 'pending', 'out_for_delivery'],
    )

    task_logger.warning(f"Overdue shipments: {overdue.count()}")
    return {'overdue_count': overdue.count()}


@app.task
def cleanup_tracking_cache():
    import redis
    r = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=1)
    keys = r.keys("tracking:*")
    removed = 0
    for key in keys:
        if not r.ttl(key):
            r.delete(key)
            removed += 1
    return {'removed': removed}


@app.task(bind=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
    print(f"[SHIPMENT-CELERY] DB_PASS={os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024')}")
