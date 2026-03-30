from django.db import models


class FuelLog(models.Model):
    vehicle = models.ForeignKey('Vehicle', on_delete=models.CASCADE, related_name='fuel_logs')
    fuel_date = models.DateField()
    quantity_liters = models.DecimalField(max_digits=8, decimal_places=2)
    cost_per_liter = models.DecimalField(max_digits=6, decimal_places=4)
    total_cost = models.DecimalField(max_digits=10, decimal_places=2)
    odometer_reading = models.IntegerField(default=0)
    fuel_type = models.CharField(max_length=20, default='diesel')
    location = models.CharField(max_length=300, blank=True)
    driver_id = models.IntegerField(null=True, blank=True)
    fuel_card = models.ForeignKey('FuelCard', null=True, blank=True, on_delete=models.SET_NULL)
    receipt_number = models.CharField(max_length=100, blank=True)
    is_verified = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vehicle_fuel_logs'
        ordering = ['-fuel_date']

    def __str__(self):
        return f"{self.vehicle.registration_plate} - {self.quantity_liters}L on {self.fuel_date}"


class FuelCard(models.Model):
    card_number = models.CharField(max_length=50, unique=True)
    card_provider = models.CharField(max_length=100, blank=True)
    pin = models.CharField(max_length=10, blank=True)
    vehicle_id = models.IntegerField(null=True, blank=True)
    assigned_driver_id = models.IntegerField(null=True, blank=True)
    credit_limit = models.DecimalField(max_digits=10, decimal_places=2, default=500)
    current_balance = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    expiry_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vehicle_fuel_cards'

    def __str__(self):
        return f"FuelCard {self.card_number} ({self.card_provider})"


class FuelCardSerializer:
    def __init__(self, card, many=False):
        self.card = card
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(c) for c in self.card]
        return self._serialize(self.card)

    def _serialize(self, c):
        return {
            'id': c.id, 'card_number': c.card_number, 'card_provider': c.card_provider,
            'pin': c.pin, 'vehicle_id': c.vehicle_id, 'assigned_driver_id': c.assigned_driver_id,
            'credit_limit': float(c.credit_limit), 'is_active': c.is_active,
        }


class FuelLogSerializer:
    def __init__(self, log, many=False):
        self.log = log
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(l) for l in self.log]
        return self._serialize(self.log)

    def _serialize(self, l):
        return {
            'id': l.id, 'vehicle_id': l.vehicle_id, 'fuel_date': str(l.fuel_date),
            'quantity_liters': float(l.quantity_liters), 'total_cost': float(l.total_cost),
            'location': l.location, 'driver_id': l.driver_id,
        }
