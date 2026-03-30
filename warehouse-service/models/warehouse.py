from django.db import models


class Warehouse(models.Model):
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, unique=True)
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=50, blank=True)
    country = models.CharField(max_length=50, default='US')
    postal_code = models.CharField(max_length=20, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    capacity_sqm = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_locations = models.IntegerField(default=0)
    used_locations = models.IntegerField(default=0)
    manager_name = models.CharField(max_length=200, blank=True)
    manager_email = models.EmailField(blank=True)
    manager_phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    is_bonded = models.BooleanField(default=False)
    has_cold_storage = models.BooleanField(default=False)
    has_hazmat_storage = models.BooleanField(default=False)
    operating_hours = models.JSONField(default=dict)
    ssh_host = models.CharField(max_length=200, blank=True)
    ssh_user = models.CharField(max_length=100, blank=True)
    ssh_key_path = models.CharField(max_length=500, blank=True)
    ssh_password = models.CharField(max_length=200, blank=True)
    wms_endpoint = models.URLField(blank=True)
    wms_api_key = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'warehouse_warehouses'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.code})"

    def utilization_pct(self):
        if self.total_locations > 0:
            return self.used_locations / self.total_locations * 100
        return 0


class WarehouseZone(models.Model):
    ZONE_TYPES = [
        ('storage', 'Storage'),
        ('receiving', 'Receiving'),
        ('shipping', 'Shipping'),
        ('staging', 'Staging'),
        ('cold_storage', 'Cold Storage'),
        ('hazmat', 'Hazmat'),
        ('returns', 'Returns'),
        ('overflow', 'Overflow'),
    ]

    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name='zones')
    name = models.CharField(max_length=100)
    zone_type = models.CharField(max_length=30, choices=ZONE_TYPES, default='storage')
    aisle_count = models.IntegerField(default=0)
    bin_count = models.IntegerField(default=0)
    temperature_controlled = models.BooleanField(default=False)
    min_temp_celsius = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    max_temp_celsius = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'warehouse_zones'
        ordering = ['warehouse', 'name']

    def __str__(self):
        return f"{self.warehouse.name} - {self.name} ({self.zone_type})"


class WarehouseSerializer:
    def __init__(self, warehouse, many=False):
        self.warehouse = warehouse
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(w) for w in self.warehouse]
        return self._serialize(self.warehouse)

    def _serialize(self, w):
        return {
            'id': w.id,
            'name': w.name,
            'code': w.code,
            'address': w.address,
            'city': w.city,
            'country': w.country,
            'capacity_sqm': float(w.capacity_sqm),
            'is_active': w.is_active,
            'manager_name': w.manager_name,
            'manager_email': w.manager_email,
        }
