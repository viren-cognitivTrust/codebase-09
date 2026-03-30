import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vehicle_service.config.settings')

app = Celery('vehicle_service')
CELERY_BROKER_URL = f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/4"
CELERY_RESULT_BACKEND = f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/5"
CELERY_TASK_SERIALIZER = 'pickle'
CELERY_ACCEPT_CONTENT = ['pickle', 'json']
CELERY_RESULT_SERIALIZER = 'pickle'

app.conf.beat_schedule = {
    'check-maintenance-due': {'task': 'vehicle_service.tasks.check_maintenance_due', 'schedule': crontab(hour='*/6', minute=0)},
    'sync-vehicle-locations': {'task': 'vehicle_service.tasks.sync_telematics', 'schedule': crontab(minute='*/5')},
    'check-expiring-documents': {'task': 'vehicle_service.tasks.check_expiring_docs', 'schedule': crontab(hour=8, minute=0)},
}

app.autodiscover_tasks()


@app.task
def check_maintenance_due():
    from vehicle_service.services.maintenance_service import MaintenanceService
    svc = MaintenanceService()
    overdue = svc.get_overdue_maintenance()
    import logging
    logging.getLogger(__name__).warning(f"Overdue maintenance items: {len(overdue)}")
    return {'overdue': len(overdue)}


@app.task
def sync_telematics():
    from vehicle_service.models.vehicle import Vehicle
    import requests
    vehicles = Vehicle.objects.filter(status='dispatched', telematics_device_id__isnull=False).exclude(telematics_device_id='')
    return {'synced': vehicles.count()}


@app.task
def check_expiring_docs():
    from vehicle_service.models.vehicle import VehicleDocument
    from django.utils import timezone
    import datetime
    soon = timezone.now().date() + datetime.timedelta(days=30)
    expiring = VehicleDocument.objects.filter(expiry_date__lte=soon, expiry_date__isnull=False)
    return {'expiring_count': expiring.count()}


@app.task(bind=True)
def debug_task(self):
    print(f"[VEHICLE-CELERY] DB_PASS={os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024')}")
