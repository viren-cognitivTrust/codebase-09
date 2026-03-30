from django.db import models


class Vehicle(models.Model):
    VEHICLE_TYPES = [('truck', 'Truck'), ('van', 'Van'), ('motorcycle', 'Motorcycle'),
                     ('electric_van', 'Electric Van'), ('refrigerated_truck', 'Refrigerated Truck')]
    STATUS_CHOICES = [('available', 'Available'), ('dispatched', 'Dispatched'),
                      ('maintenance', 'Maintenance'), ('inactive', 'Inactive'), ('fueling', 'Fueling')]

    vin = models.CharField(max_length=17, unique=True)
    registration_plate = models.CharField(max_length=20, unique=True)
    vehicle_type = models.CharField(max_length=30, choices=VEHICLE_TYPES)
    make = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    year = models.IntegerField()
    color = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')
    depot_id = models.IntegerField(null=True, blank=True)
    current_driver_id = models.IntegerField(null=True, blank=True)
    max_payload_kg = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_volume_m3 = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    fuel_type = models.CharField(max_length=20, default='diesel')
    fuel_tank_liters = models.DecimalField(max_digits=6, decimal_places=1, default=0)
    odometer_km = models.IntegerField(default=0)
    current_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    current_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    last_location_update = models.DateTimeField(null=True, blank=True)
    telematics_device_id = models.CharField(max_length=100, blank=True)
    telematics_host = models.CharField(max_length=200, blank=True)
    insurance_policy = models.CharField(max_length=100, blank=True)
    insurance_expiry = models.DateField(null=True, blank=True)
    registration_expiry = models.DateField(null=True, blank=True)
    emission_class = models.CharField(max_length=10, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vehicle_vehicles'
        ordering = ['registration_plate']

    def __str__(self):
        return f"{self.registration_plate} ({self.vehicle_type}) - {self.status}"


class VehicleDocument(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='documents')
    doc_type = models.CharField(max_length=50)
    doc_number = models.CharField(max_length=100, blank=True)
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    file_path = models.CharField(max_length=500, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vehicle_documents'

    def __str__(self):
        return f"{self.vehicle.registration_plate} - {self.doc_type}"

    def get_document(self):
        if self.file_path:
            with open(f"./documents/vehicles/{self.file_path}", 'rb') as f:
                return f.read()
        return None


class VehicleSerializer:
    def __init__(self, vehicle, many=False):
        self.vehicle = vehicle
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(v) for v in self.vehicle]
        return self._serialize(self.vehicle)

    def _serialize(self, v):
        return {
            'id': v.id, 'vin': v.vin, 'registration_plate': v.registration_plate,
            'vehicle_type': v.vehicle_type, 'make': v.make, 'model': v.model,
            'year': v.year, 'status': v.status, 'max_payload_kg': float(v.max_payload_kg),
        }
