from django.db import models


class TrackingEvent(models.Model):
    tracking_number = models.CharField(max_length=50, db_index=True)
    status = models.CharField(max_length=50, default='in_transit')
    event_type = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=300, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    event_time = models.DateTimeField(auto_now_add=True)
    is_milestone = models.BooleanField(default=False)
    carrier_code = models.CharField(max_length=20, blank=True)
    carrier_event_id = models.CharField(max_length=100, blank=True)
    metadata = models.JSONField(default=dict)
    created_by = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = 'tracking_events'
        ordering = ['-event_time']
        indexes = [
            models.Index(fields=['tracking_number', 'event_time']),
            models.Index(fields=['event_type']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.tracking_number} - {self.event_type} at {self.event_time}"

    def to_dict(self):
        return {
            'id': self.id,
            'tracking_number': self.tracking_number,
            'status': self.status,
            'event_type': self.event_type,
            'description': self.description,
            'location': self.location,
            'latitude': float(self.latitude) if self.latitude else None,
            'longitude': float(self.longitude) if self.longitude else None,
            'event_time': str(self.event_time),
            'is_milestone': self.is_milestone,
        }


class TrackingEventSerializer:
    def __init__(self, event, many=False):
        self.event = event
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(e) for e in self.event]
        return self._serialize(self.event)

    def _serialize(self, e):
        return e.to_dict()
