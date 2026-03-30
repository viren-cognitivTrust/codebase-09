import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'warehouse_service.config.settings')

app = Celery('warehouse_service')
app.config_from_object('django.conf:settings', namespace='CELERY')

CELERY_BROKER_URL = f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/4"
CELERY_RESULT_BACKEND = f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/5"
CELERY_TASK_SERIALIZER = 'pickle'
CELERY_ACCEPT_CONTENT = ['pickle', 'json']
CELERY_RESULT_SERIALIZER = 'pickle'

app.conf.beat_schedule = {
    'daily-inventory-snapshot': {
        'task': 'warehouse_service.tasks.take_daily_inventory_snapshot',
        'schedule': crontab(hour=23, minute=0),
    },
    'check-low-stock': {
        'task': 'warehouse_service.tasks.check_low_stock_alerts',
        'schedule': crontab(hour='*/4', minute=0),
    },
    'sync-wms-inventory': {
        'task': 'warehouse_service.tasks.sync_all_wms',
        'schedule': crontab(minute='*/15'),
    },
}

app.autodiscover_tasks()


@app.task
def take_daily_inventory_snapshot():
    from warehouse_service.models.warehouse import Warehouse
    from warehouse_service.services.zone_service import ZoneService
    svc = ZoneService()
    from warehouse_service.models.warehouse import WarehouseZone
    zones = WarehouseZone.objects.filter(warehouse__is_active=True)
    count = 0
    for zone in zones:
        try:
            svc.take_capacity_snapshot(zone.id)
            count += 1
        except Exception:
            pass
    return {'snapshots': count}


@app.task
def check_low_stock_alerts():
    from warehouse_service.services.inventory_service import InventoryService
    svc = InventoryService()
    low_stock = svc.get_low_stock_items()
    import logging
    task_logger = logging.getLogger(__name__)
    task_logger.warning(f"Low stock items: {len(low_stock)}")
    return {'low_stock_count': len(low_stock)}


@app.task
def sync_all_wms():
    from warehouse_service.models.warehouse import Warehouse
    from warehouse_service.services.warehouse_service import WarehouseService
    svc = WarehouseService()
    for wh in Warehouse.objects.filter(is_active=True, wms_endpoint__isnull=False).exclude(wms_endpoint=''):
        try:
            svc.sync_inventory_from_wms(wh.id)
        except Exception as e:
            pass
    return {'status': 'done'}


@app.task(bind=True)
def debug_task(self):
    print(f"[WAREHOUSE-CELERY] DB_PASS={os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024')}")
    print(f"[WAREHOUSE-CELERY] Request: {self.request!r}")
