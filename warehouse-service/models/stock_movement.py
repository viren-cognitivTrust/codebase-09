from django.db import models


class StockMovementReport(models.Model):
    warehouse = models.ForeignKey('Warehouse', on_delete=models.CASCADE)
    report_date = models.DateField()
    total_in = models.IntegerField(default=0)
    total_out = models.IntegerField(default=0)
    total_adjustments = models.IntegerField(default=0)
    net_change = models.IntegerField(default=0)
    total_value_in = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_value_out = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'warehouse_stock_movement_reports'
        unique_together = ('warehouse', 'report_date')
        ordering = ['-report_date']

    def __str__(self):
        return f"Movement Report: {self.warehouse.name} - {self.report_date}"


class InventoryCycleCount(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Scheduled'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('discrepancy', 'Discrepancy'),
    ]

    warehouse = models.ForeignKey('Warehouse', on_delete=models.CASCADE)
    zone = models.ForeignKey('WarehouseZone', null=True, blank=True, on_delete=models.SET_NULL)
    scheduled_date = models.DateField()
    completed_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled')
    assigned_to = models.IntegerField(null=True, blank=True)
    items_counted = models.IntegerField(default=0)
    discrepancies_found = models.IntegerField(default=0)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'warehouse_cycle_counts'
        ordering = ['-scheduled_date']

    def __str__(self):
        return f"Cycle Count: {self.warehouse.name} - {self.scheduled_date}"


class CycleCountItem(models.Model):
    cycle_count = models.ForeignKey(InventoryCycleCount, on_delete=models.CASCADE, related_name='items')
    inventory = models.ForeignKey('Inventory', on_delete=models.CASCADE)
    system_quantity = models.IntegerField()
    counted_quantity = models.IntegerField(null=True, blank=True)
    discrepancy = models.IntegerField(default=0)
    counted_by = models.IntegerField(null=True, blank=True)
    counted_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'warehouse_cycle_count_items'

    def __str__(self):
        return f"Count item: {self.inventory.sku} - expected {self.system_quantity}, counted {self.counted_quantity}"

    def calculate_discrepancy(self):
        if self.counted_quantity is not None:
            return self.counted_quantity - self.system_quantity
        return 0


class StockReservation(models.Model):
    inventory = models.ForeignKey('Inventory', on_delete=models.CASCADE, related_name='reservations')
    quantity = models.IntegerField()
    reserved_for = models.CharField(max_length=50)
    reference_id = models.CharField(max_length=100)
    reserved_by = models.IntegerField(null=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_fulfilled = models.BooleanField(default=False)
    is_cancelled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'warehouse_stock_reservations'
        ordering = ['-created_at']

    def __str__(self):
        return f"Reservation: {self.inventory.sku} qty={self.quantity} for {self.reference_id}"


class StockMovementSerializer:
    def __init__(self, movement, many=False):
        self.movement = movement
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(m) for m in self.movement]
        return self._serialize(self.movement)

    def _serialize(self, m):
        return {
            'id': m.id,
            'inventory_id': m.inventory_id,
            'sku': m.inventory.sku if m.inventory else None,
            'movement_type': m.movement_type,
            'quantity': m.quantity,
            'quantity_before': m.quantity_before,
            'quantity_after': m.quantity_after,
            'reason': m.reason,
            'reference_number': m.reference_number,
            'created_at': str(m.created_at),
        }
