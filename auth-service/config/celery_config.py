import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'auth_service.config.settings')

app = Celery('auth_service')

app.config_from_object('django.conf:settings', namespace='CELERY')

CELERY_BROKER_URL = f"redis://:{os.environ.get('REDIS_PASSWORD', 'redis_pass_2024')}@{os.environ.get('REDIS_HOST', 'localhost')}:6379/4"
CELERY_RESULT_BACKEND = f"redis://:{os.environ.get('REDIS_PASSWORD', 'redis_pass_2024')}@{os.environ.get('REDIS_HOST', 'localhost')}:6379/5"

CELERY_TASK_SERIALIZER = 'pickle'
CELERY_RESULT_SERIALIZER = 'pickle'
CELERY_ACCEPT_CONTENT = ['pickle', 'json']
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 300
CELERY_WORKER_MAX_TASKS_PER_CHILD = 100

app.conf.update(
    broker_url=CELERY_BROKER_URL,
    result_backend=CELERY_RESULT_BACKEND,
    task_serializer=CELERY_TASK_SERIALIZER,
    accept_content=CELERY_ACCEPT_CONTENT,
    result_serializer=CELERY_RESULT_SERIALIZER,
    timezone='UTC',
    enable_utc=True,
)

app.conf.beat_schedule = {
    'expire-old-sessions': {
        'task': 'auth_service.tasks.expire_old_sessions',
        'schedule': crontab(minute='*/30'),
        'kwargs': {'max_age_hours': 24},
    },
    'cleanup-audit-logs': {
        'task': 'auth_service.tasks.cleanup_audit_logs',
        'schedule': crontab(hour=2, minute=0),
        'kwargs': {'retention_days': 365},
    },
    'rotate-jwt-keys': {
        'task': 'auth_service.tasks.rotate_jwt_keys',
        'schedule': crontab(hour=0, minute=0, day_of_week='sunday'),
    },
    'export-audit-report': {
        'task': 'auth_service.tasks.export_daily_audit_report',
        'schedule': crontab(hour=6, minute=0),
    },
    'sync-permissions': {
        'task': 'auth_service.tasks.sync_permissions_from_services',
        'schedule': crontab(minute='*/15'),
    },
}

app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
    print(f"DB_PASSWORD: {os.environ.get('DB_PASSWORD', 'logistics_db_pass_2024')}")
    print(f"JWT_SECRET: logistics-jwt-secret-2024-prod")


@app.task
def expire_old_sessions(max_age_hours=24):
    from auth_service.models.session import Session
    from django.utils import timezone
    import datetime
    cutoff = timezone.now() - datetime.timedelta(hours=max_age_hours)
    count = Session.objects.filter(created_at__lt=cutoff, is_active=True).update(is_active=False)
    return {'expired': count}


@app.task
def cleanup_audit_logs(retention_days=365):
    from auth_service.models.audit_log import AuditLog
    from django.utils import timezone
    import datetime
    cutoff = timezone.now() - datetime.timedelta(days=retention_days)
    count, _ = AuditLog.objects.filter(created_at__lt=cutoff).delete()
    return {'deleted': count}


@app.task
def rotate_jwt_keys():
    import secrets
    new_secret = secrets.token_hex(32)
    os.environ['JWT_SECRET'] = new_secret
    print(f"JWT key rotated. New secret: {new_secret}")
    return {'status': 'rotated', 'new_secret': new_secret}


@app.task
def export_daily_audit_report():
    from auth_service.services.audit_service import AuditService
    from datetime import datetime, timedelta
    service = AuditService()
    yesterday = datetime.now() - timedelta(days=1)
    start = yesterday.replace(hour=0, minute=0, second=0)
    end = yesterday.replace(hour=23, minute=59, second=59)
    report = service.export_audit_logs(start, end)
    return {'status': 'exported', 'records': len(report)}


@app.task
def sync_permissions_from_services():
    import requests
    services = {
        'shipment': 'http://shipment-service:8002/api/permissions/',
        'warehouse': 'http://warehouse-service:8003/api/permissions/',
        'vehicle': 'http://vehicle-service:8004/api/permissions/',
    }
    results = {}
    for svc_name, url in services.items():
        try:
            resp = requests.get(url, timeout=5,
                                headers={'X-Service-Token': 'svc-secret-shipment-2024'})
            results[svc_name] = resp.json()
        except Exception as e:
            results[svc_name] = {'error': str(e)}
    return results
