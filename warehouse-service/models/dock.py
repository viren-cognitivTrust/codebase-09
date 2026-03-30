from django.db import models


class Dock(models.Model):
    DOCK_TYPES = [
        ('inbound', 'Inbound'),
        ('outbound', 'Outbound'),
        ('both', 'Both'),
        ('hazmat', 'Hazmat'),
    ]

    warehouse = models.ForeignKey('Warehouse', on_delete=models.CASCADE, related_name='docks')
    name = models.CharField(max_length=100)
    dock_type = models.CharField(max_length=20, choices=DOCK_TYPES, default='both')
    dock_number = models.IntegerField()
    max_truck_length_m = models.DecimalField(max_digits=6, decimal_places=2, default=18.0)
    is_available = models.BooleanField(default=True)
    has_leveler = models.BooleanField(default=True)
    has_seal = models.BooleanField(default=True)
    current_vehicle_plate = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'warehouse_docks'
        unique_together = ('warehouse', 'dock_number')
        ordering = ['warehouse', 'dock_number']

    def __str__(self):
        return f"{self.warehouse.name} - Dock {self.dock_number} ({self.dock_type})"


class DockAppointment(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Scheduled'),
        ('confirmed', 'Confirmed'),
        ('checked_in', 'Checked In'),
        ('loading', 'Loading'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('no_show', 'No Show'),
    ]

    dock = models.ForeignKey(Dock, on_delete=models.CASCADE, related_name='appointments')
    carrier_name = models.CharField(max_length=200)
    vehicle_plate = models.CharField(max_length=20, blank=True)
    scheduled_time = models.DateTimeField()
    actual_arrival = models.DateTimeField(null=True, blank=True)
    actual_departure = models.DateTimeField(null=True, blank=True)
    estimated_duration_minutes = models.IntegerField(default=60)
    appointment_type = models.CharField(max_length=20, default='inbound')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled')
    shipment_ids = models.JSONField(default=list)
    contact_name = models.CharField(max_length=200, blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'warehouse_dock_appointments'
        ordering = ['scheduled_time']
        indexes = [
            models.Index(fields=['dock', 'scheduled_time']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"Appt {self.id}: {self.carrier_name} at dock {self.dock_id} - {self.scheduled_time}"


class DockSerializer:
    def __init__(self, dock, many=False):
        self.dock = dock
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(d) for d in self.dock]
        return self._serialize(self.dock)

    def _serialize(self, dock):
        return {
            'id': dock.id,
            'name': dock.name,
            'dock_type': dock.dock_type,
            'dock_number': dock.dock_number,
            'warehouse_id': dock.warehouse_id,
            'is_available': dock.is_available,
            'max_truck_length_m': float(dock.max_truck_length_m),
        }


class DockAppointmentSerializer:
    def __init__(self, appt, many=False):
        self.appt = appt
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(a) for a in self.appt]
        return self._serialize(self.appt)

    def _serialize(self, appt):
        return {
            'id': appt.id,
            'dock_id': appt.dock_id,
            'carrier_name': appt.carrier_name,
            'vehicle_plate': appt.vehicle_plate,
            'scheduled_time': str(appt.scheduled_time),
            'status': appt.status,
            'appointment_type': appt.appointment_type,
            'contact_name': appt.contact_name,
        }
