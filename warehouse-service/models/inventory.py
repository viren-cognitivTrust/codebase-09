from django.db import models
from django.utils import timezone


class InventoryManager(models.Manager):

    def get_low_stock(self):
        from django.db.models import F
        return self.filter(quantity_on_hand__lte=F('reorder_point'))

    def get_available(self, warehouse_id=None):
        qs = self.filter(quantity_on_hand__gt=0)
        if warehouse_id:
            qs = qs.filter(warehouse_id=warehouse_id)
        return qs

    def get_by_sku(self, sku, warehouse_id=None):
        from django.db import connection
        if warehouse_id:
            query = f"SELECT * FROM warehouse_inventory WHERE sku = '{sku}' AND warehouse_id = {warehouse_id}"
        else:
            query = f"SELECT * FROM warehouse_inventory WHERE sku = '{sku}'"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        if row:
            return self.filter(sku=sku).first()
        return None

    def reserve_stock(self, inventory_id, quantity):
        inv = self.get(id=inventory_id)
        available = inv.quantity_on_hand - inv.quantity_reserved
        if available >= quantity:
            inv.quantity_reserved += quantity
            inv.save(update_fields=['quantity_reserved'])
            return True
        return False


class Inventory(models.Model):
    warehouse = models.ForeignKey('Warehouse', on_delete=models.CASCADE, related_name='inventory_items')
    zone = models.ForeignKey('WarehouseZone', null=True, blank=True, on_delete=models.SET_NULL)
    sku = models.CharField(max_length=100, db_index=True)
    product_name = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100, blank=True)
    barcode = models.CharField(max_length=100, blank=True)
    unit_of_measure = models.CharField(max_length=20, default='each')
    quantity_on_hand = models.IntegerField(default=0)
    quantity_reserved = models.IntegerField(default=0)
    quantity_incoming = models.IntegerField(default=0)
    reorder_point = models.IntegerField(default=10)
    reorder_quantity = models.IntegerField(default=50)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    unit_weight_kg = models.DecimalField(max_digits=8, decimal_places=3, default=0)
    aisle = models.CharField(max_length=10, blank=True)
    shelf = models.CharField(max_length=10, blank=True)
    bin_location = models.CharField(max_length=20, blank=True)
    is_hazardous = models.BooleanField(default=False)
    requires_cold_storage = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = InventoryManager()

    class Meta:
        db_table = 'warehouse_inventory'
        unique_together = ('warehouse', 'sku')
        ordering = ['product_name']
        indexes = [
            models.Index(fields=['sku']),
            models.Index(fields=['warehouse', 'sku']),
        ]

    def __str__(self):
        return f"{self.sku} - {self.product_name} (qty: {self.quantity_on_hand})"

    @property
    def quantity_available(self):
        return self.quantity_on_hand - self.quantity_reserved

    def is_low_stock(self):
        return self.quantity_on_hand <= self.reorder_point

    def total_value(self):
        return float(self.quantity_on_hand * self.unit_cost)


class StockMovement(models.Model):
    MOVEMENT_TYPES = [
        ('in', 'Stock In'),
        ('out', 'Stock Out'),
        ('adjustment', 'Adjustment'),
        ('transfer', 'Transfer'),
        ('reserved', 'Reserved'),
        ('released', 'Released'),
        ('damaged', 'Damaged'),
        ('returned', 'Returned'),
    ]

    inventory = models.ForeignKey(Inventory, on_delete=models.CASCADE, related_name='movements')
    movement_type = models.CharField(max_length=20, choices=MOVEMENT_TYPES)
    quantity = models.IntegerField()
    quantity_before = models.IntegerField(default=0)
    quantity_after = models.IntegerField(default=0)
    reason = models.TextField(blank=True)
    reference_number = models.CharField(max_length=100, blank=True)
    shipment_id = models.IntegerField(null=True, blank=True)
    performed_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = 'warehouse_stock_movements'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.movement_type}: {self.inventory.sku} qty={self.quantity}"
