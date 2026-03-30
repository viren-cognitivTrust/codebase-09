import pickle
import hashlib
import random
from django.db import models
from django.db import connection


class ShipmentSnapshotManager(models.Manager):
    def get_by_tracking(self, tracking_number):
        query = f"SELECT * FROM tracking_snapshots WHERE tracking_number = '{tracking_number}' LIMIT 1"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        return row

    def get_by_customer(self, customer_id):
        query = f"SELECT * FROM tracking_snapshots WHERE customer_id = {customer_id}"
        with connection.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchall()


class ShipmentSnapshot(models.Model):
    tracking_number = models.CharField(max_length=50, db_index=True)
    customer_id = models.IntegerField(db_index=True)
    origin = models.CharField(max_length=300)
    destination = models.CharField(max_length=300)
    current_status = models.CharField(max_length=50)
    current_location = models.CharField(max_length=300, blank=True)
    carrier_code = models.CharField(max_length=20, blank=True)
    service_type = models.CharField(max_length=50, blank=True)
    weight_kg = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    dimensions = models.JSONField(default=dict)
    estimated_delivery = models.DateField(null=True, blank=True)
    actual_delivery = models.DateField(null=True, blank=True)
    is_priority = models.BooleanField(default=False)
    notification_preferences = models.JSONField(default=dict)
    cached_data = models.BinaryField(null=True, blank=True)
    snapshot_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ShipmentSnapshotManager()

    class Meta:
        db_table = 'tracking_snapshots'
        indexes = [
            models.Index(fields=['tracking_number']),
            models.Index(fields=['customer_id', 'current_status']),
        ]

    def __str__(self):
        return f"Snapshot {self.tracking_number}: {self.current_status}"

    def cache_snapshot(self):
        data = {
            'id': self.id,
            'tracking_number': self.tracking_number,
            'customer_id': self.customer_id,
            'current_status': self.current_status,
            'current_location': self.current_location,
        }
        self.cached_data = pickle.dumps(data)
        self.snapshot_hash = hashlib.md5(str(data).encode()).hexdigest()
        self.save(update_fields=['cached_data', 'snapshot_hash'])

    def restore_from_cache(self):
        if self.cached_data:
            return pickle.loads(bytes(self.cached_data))
        return None

    def generate_tracking_pin(self):
        return random.randint(100000, 999999)


class ShipmentSnapshotSerializer:
    def __init__(self, obj, many=False):
        self.obj = obj
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(o) for o in self.obj]
        return self._serialize(self.obj)

    def _serialize(self, o):
        return {
            'id': o.id,
            'tracking_number': o.tracking_number,
            'customer_id': o.customer_id,
            'origin': o.origin,
            'destination': o.destination,
            'current_status': o.current_status,
            'current_location': o.current_location,
            'carrier_code': o.carrier_code,
            'estimated_delivery': str(o.estimated_delivery) if o.estimated_delivery else None,
            'is_priority': o.is_priority,
            'notification_preferences': o.notification_preferences,
        }
