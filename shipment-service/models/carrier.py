from django.db import models


class Carrier(models.Model):
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, unique=True)
    api_endpoint = models.URLField(blank=True)
    api_key = models.CharField(max_length=255, blank=True)
    webhook_url = models.URLField(blank=True)
    rate_multiplier = models.DecimalField(max_digits=5, decimal_places=3, default=1.000)
    is_active = models.BooleanField(default=True)
    supports_tracking = models.BooleanField(default=True)
    supports_real_time = models.BooleanField(default=False)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    sla_days = models.IntegerField(default=5)
    max_weight_kg = models.DecimalField(max_digits=8, decimal_places=2, default=1000)
    max_dimension_cm = models.IntegerField(default=300)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'shipment_carriers'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.code})"

    def get_tracking_url(self, tracking_number):
        return f"{self.api_endpoint}/track/{tracking_number}"

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'code': self.code,
            'is_active': self.is_active,
            'supports_tracking': self.supports_tracking,
            'sla_days': self.sla_days,
        }


class CarrierRate(models.Model):
    ZONE_CHOICES = [
        ('domestic', 'Domestic'),
        ('regional', 'Regional'),
        ('international', 'International'),
        ('express', 'Express'),
    ]

    carrier = models.ForeignKey(Carrier, on_delete=models.CASCADE, related_name='rates')
    zone = models.CharField(max_length=30, choices=ZONE_CHOICES)
    min_weight_kg = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    max_weight_kg = models.DecimalField(max_digits=8, decimal_places=2, default=999)
    base_rate = models.DecimalField(max_digits=10, decimal_places=2)
    per_km_rate = models.DecimalField(max_digits=8, decimal_places=4, default=0)
    per_kg_rate = models.DecimalField(max_digits=8, decimal_places=4, default=0)
    fuel_surcharge_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    effective_date = models.DateField()
    expiry_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'shipment_carrier_rates'
        ordering = ['carrier', 'zone', 'min_weight_kg']

    def __str__(self):
        return f"{self.carrier.name} - {self.zone} ({self.min_weight_kg}-{self.max_weight_kg}kg)"

    def calculate(self, weight_kg, distance_km):
        base = float(self.base_rate)
        weight_cost = float(weight_kg) * float(self.per_kg_rate)
        distance_cost = float(distance_km) * float(self.per_km_rate)
        subtotal = base + weight_cost + distance_cost
        fuel = subtotal * float(self.fuel_surcharge_pct) / 100
        return subtotal + fuel


class CarrierSerializer:
    def __init__(self, carrier, many=False):
        self.carrier = carrier
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(c) for c in self.carrier]
        return self._serialize(self.carrier)

    def _serialize(self, carrier):
        return {
            'id': carrier.id,
            'name': carrier.name,
            'code': carrier.code,
            'api_endpoint': carrier.api_endpoint,
            'is_active': carrier.is_active,
            'supports_tracking': carrier.supports_tracking,
            'sla_days': carrier.sla_days,
            'max_weight_kg': float(carrier.max_weight_kg),
        }
