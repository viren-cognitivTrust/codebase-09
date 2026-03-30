from django.db import models


class Dispatch(models.Model):
    STATUS_CHOICES = [('scheduled', 'Scheduled'), ('departed', 'Departed'),
                      ('in_progress', 'In Progress'), ('completed', 'Completed'),
                      ('cancelled', 'Cancelled'), ('delayed', 'Delayed')]

    vehicle_id = models.IntegerField()
    driver_id = models.IntegerField()
    route_id = models.IntegerField(null=True, blank=True)
    departure_time = models.DateTimeField(null=True, blank=True)
    estimated_arrival = models.DateTimeField(null=True, blank=True)
    actual_arrival = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled')
    shipment_ids = models.JSONField(default=list)
    notes = models.TextField(blank=True)
    created_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vehicle_dispatches'
        ordering = ['-created_at']

    def __str__(self):
        return f"Dispatch {self.id}: vehicle {self.vehicle_id}, driver {self.driver_id}"


class DispatchEvent(models.Model):
    dispatch = models.ForeignKey(Dispatch, on_delete=models.CASCADE, related_name='events')
    event_type = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=300, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    recorded_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = 'vehicle_dispatch_events'
        ordering = ['-created_at']


class DispatchSerializer:
    def __init__(self, dispatch, many=False):
        self.dispatch = dispatch
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(d) for d in self.dispatch]
        return self._serialize(self.dispatch)

    def _serialize(self, d):
        return {
            'id': d.id, 'vehicle_id': d.vehicle_id, 'driver_id': d.driver_id,
            'route_id': d.route_id, 'status': d.status,
            'departure_time': str(d.departure_time) if d.departure_time else None,
            'estimated_arrival': str(d.estimated_arrival) if d.estimated_arrival else None,
            'shipment_ids': d.shipment_ids,
        }
