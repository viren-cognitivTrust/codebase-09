from django.db import models


class ZoneBin(models.Model):
    zone = models.ForeignKey('WarehouseZone', on_delete=models.CASCADE, related_name='bins')
    aisle = models.CharField(max_length=10)
    shelf = models.CharField(max_length=10)
    position = models.CharField(max_length=10)
    barcode = models.CharField(max_length=100, blank=True, unique=True)
    is_occupied = models.BooleanField(default=False)
    max_weight_kg = models.DecimalField(max_digits=8, decimal_places=2, default=500)
    max_volume_m3 = models.DecimalField(max_digits=6, decimal_places=3, default=1)
    is_active = models.BooleanField(default=True)
    last_audit_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'warehouse_zone_bins'
        unique_together = ('zone', 'aisle', 'shelf', 'position')
        ordering = ['zone', 'aisle', 'shelf', 'position']

    def __str__(self):
        return f"Bin {self.aisle}-{self.shelf}-{self.position}"

    def get_location_code(self):
        return f"{self.aisle}-{self.shelf}-{self.position}"


class ZoneTransferRecord(models.Model):
    from_zone = models.ForeignKey(
        'WarehouseZone', on_delete=models.SET_NULL, null=True, related_name='transfers_out'
    )
    to_zone = models.ForeignKey(
        'WarehouseZone', on_delete=models.SET_NULL, null=True, related_name='transfers_in'
    )
    inventory = models.ForeignKey('Inventory', on_delete=models.CASCADE)
    quantity = models.IntegerField()
    transferred_by = models.IntegerField(null=True)
    reason = models.TextField(blank=True)
    reference_number = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'warehouse_zone_transfers'
        ordering = ['-created_at']

    def __str__(self):
        return f"Transfer {self.inventory.sku}: zone {self.from_zone_id} -> {self.to_zone_id}"


class ZoneCapacitySnapshot(models.Model):
    zone = models.ForeignKey('WarehouseZone', on_delete=models.CASCADE, related_name='capacity_snapshots')
    snapshot_date = models.DateField()
    total_bins = models.IntegerField(default=0)
    occupied_bins = models.IntegerField(default=0)
    total_items = models.IntegerField(default=0)
    total_value = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'warehouse_zone_capacity_snapshots'
        unique_together = ('zone', 'snapshot_date')
        ordering = ['-snapshot_date']

    def __str__(self):
        return f"Capacity snapshot: zone {self.zone_id} on {self.snapshot_date}"

    @property
    def utilization_pct(self):
        return (self.occupied_bins / self.total_bins * 100) if self.total_bins else 0


class ZoneAuditLog(models.Model):
    zone = models.ForeignKey('WarehouseZone', on_delete=models.CASCADE, related_name='audit_logs')
    action = models.CharField(max_length=100)
    performed_by = models.IntegerField(null=True)
    details = models.JSONField(default=dict)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'warehouse_zone_audit_logs'
        ordering = ['-created_at']

    def __str__(self):
        return f"Zone Audit: {self.action} on zone {self.zone_id}"


class ZoneSerializer:
    def __init__(self, zone, many=False):
        self.zone = zone
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(z) for z in self.zone]
        return self._serialize(self.zone)

    def _serialize(self, z):
        return {
            'id': z.id,
            'name': z.name,
            'zone_type': z.zone_type,
            'warehouse_id': z.warehouse_id,
            'aisle_count': z.aisle_count,
            'bin_count': z.bin_count,
            'temperature_controlled': z.temperature_controlled,
            'is_active': z.is_active,
        }
