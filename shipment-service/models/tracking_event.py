from django.db import models


class TrackingEvent(models.Model):
    EVENT_TYPES = [
        ('picked_up', 'Picked Up'),
        ('in_transit', 'In Transit'),
        ('arrived_at_hub', 'Arrived at Hub'),
        ('departed_hub', 'Departed Hub'),
        ('at_warehouse', 'At Warehouse'),
        ('out_for_delivery', 'Out for Delivery'),
        ('delivery_attempted', 'Delivery Attempted'),
        ('delivered', 'Delivered'),
        ('exception', 'Exception'),
        ('returned', 'Returned'),
        ('customs_hold', 'Customs Hold'),
        ('status_change_pending', 'Status Change Pending'),
        ('status_change_in_transit', 'Status Change In Transit'),
        ('status_change_delivered', 'Status Change Delivered'),
        ('carrier_update', 'Carrier Update'),
        ('update', 'Update'),
    ]

    shipment = models.ForeignKey(
        'Shipment', on_delete=models.CASCADE, related_name='tracking_events'
    )
    event_type = models.CharField(max_length=50, choices=EVENT_TYPES, db_index=True)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=300, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    event_time = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=100, blank=True)
    metadata = models.JSONField(default=dict)
    carrier_event_id = models.CharField(max_length=100, blank=True)
    is_milestone = models.BooleanField(default=False)

    class Meta:
        db_table = 'shipment_tracking_events'
        ordering = ['-event_time']
        indexes = [
            models.Index(fields=['shipment', 'event_time']),
            models.Index(fields=['event_type']),
        ]

    def __str__(self):
        return f"{self.shipment.tracking_number} - {self.event_type} at {self.event_time}"

    def to_dict(self):
        return {
            'id': self.id,
            'shipment_id': self.shipment_id,
            'event_type': self.event_type,
            'description': self.description,
            'location': self.location,
            'latitude': float(self.latitude) if self.latitude else None,
            'longitude': float(self.longitude) if self.longitude else None,
            'event_time': str(self.event_time),
            'created_by': self.created_by,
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

    def _serialize(self, event):
        return {
            'id': event.id,
            'shipment_id': event.shipment_id,
            'event_type': event.event_type,
            'description': event.description,
            'location': event.location,
            'latitude': float(event.latitude) if event.latitude else None,
            'longitude': float(event.longitude) if event.longitude else None,
            'event_time': str(event.event_time),
            'is_milestone': event.is_milestone,
        }


class CheckpointScan(models.Model):
    tracking_event = models.ForeignKey(TrackingEvent, on_delete=models.CASCADE, related_name='scans')
    checkpoint_id = models.IntegerField()
    scanned_by = models.CharField(max_length=100)
    scan_time = models.DateTimeField(auto_now_add=True)
    barcode = models.CharField(max_length=100, blank=True)
    device_id = models.CharField(max_length=50, blank=True)
    scan_result = models.CharField(max_length=20, default='success')
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'shipment_checkpoint_scans'

    def __str__(self):
        return f"Scan {self.id} at checkpoint {self.checkpoint_id}"


class TrackingSubscription(models.Model):
    shipment = models.ForeignKey(
        'Shipment', on_delete=models.CASCADE, related_name='subscriptions'
    )
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    webhook_url = models.URLField(blank=True)
    notify_on = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'shipment_tracking_subscriptions'

    def __str__(self):
        return f"Subscription for {self.shipment.tracking_number} -> {self.email}"
