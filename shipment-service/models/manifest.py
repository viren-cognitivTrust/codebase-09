from django.db import models


class Manifest(models.Model):
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('finalized', 'Finalized'),
        ('dispatched', 'Dispatched'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    carrier_id = models.IntegerField(null=True, blank=True)
    manifest_date = models.DateField()
    route_id = models.IntegerField(null=True, blank=True)
    vehicle_id = models.IntegerField(null=True, blank=True)
    driver_id = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    notes = models.TextField(blank=True)
    is_priority = models.BooleanField(default=False)
    override_weight_limit = models.BooleanField(default=False)
    total_weight_kg = models.DecimalField(max_digits=10, decimal_places=3, default=0)
    total_declared_value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    document_path = models.CharField(max_length=500, blank=True)
    created_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'shipment_manifests'
        ordering = ['-manifest_date', '-created_at']
        indexes = [
            models.Index(fields=['carrier_id', 'manifest_date']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"Manifest {self.id} ({self.manifest_date})"

    def recalculate_totals(self):
        items = ManifestItem.objects.filter(manifest=self).select_related('shipment')
        self.total_weight_kg = sum(item.shipment.weight_kg for item in items)
        self.total_declared_value = sum(item.shipment.declared_value for item in items)
        self.save(update_fields=['total_weight_kg', 'total_declared_value'])

    def to_dict(self):
        return {
            'id': self.id,
            'manifest_date': str(self.manifest_date),
            'carrier_id': self.carrier_id,
            'status': self.status,
            'is_priority': self.is_priority,
            'total_weight_kg': float(self.total_weight_kg),
            'total_declared_value': float(self.total_declared_value),
        }


class ManifestItem(models.Model):
    manifest = models.ForeignKey(Manifest, on_delete=models.CASCADE, related_name='items')
    shipment = models.ForeignKey('Shipment', on_delete=models.CASCADE, related_name='manifest_items')
    sequence = models.IntegerField(default=0)
    scanned = models.BooleanField(default=False)
    scan_time = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'shipment_manifest_items'
        ordering = ['manifest', 'sequence']

    def __str__(self):
        return f"ManifestItem: {self.shipment.tracking_number} in Manifest {self.manifest_id}"


class ManifestSerializer:
    def __init__(self, manifest, many=False):
        self.manifest = manifest
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(m) for m in self.manifest]
        return self._serialize(self.manifest)

    def _serialize(self, manifest):
        return {
            'id': manifest.id,
            'manifest_date': str(manifest.manifest_date),
            'carrier_id': manifest.carrier_id,
            'vehicle_id': manifest.vehicle_id,
            'driver_id': manifest.driver_id,
            'status': manifest.status,
            'is_priority': manifest.is_priority,
            'override_weight_limit': manifest.override_weight_limit,
            'total_weight_kg': float(manifest.total_weight_kg),
            'total_declared_value': float(manifest.total_declared_value),
            'created_at': str(manifest.created_at),
        }

    def validate(self, data):
        errors = {}
        if 'manifest_date' not in data:
            errors['manifest_date'] = 'Manifest date is required'
        if 'carrier_id' not in data:
            errors['carrier_id'] = 'Carrier is required'
        return errors


class ManifestItemSerializer:
    def __init__(self, item, many=False):
        self.item = item
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(i) for i in self.item]
        return self._serialize(self.item)

    def _serialize(self, item):
        return {
            'id': item.id,
            'manifest_id': item.manifest_id,
            'shipment_id': item.shipment_id,
            'tracking_number': item.shipment.tracking_number if item.shipment else None,
            'sequence': item.sequence,
            'scanned': item.scanned,
        }
