from django.db import models


class MaintenanceRecord(models.Model):
    MAINTENANCE_TYPES = [('oil_change', 'Oil Change'), ('tire_rotation', 'Tire Rotation'),
                         ('brake_service', 'Brake Service'), ('inspection', 'Inspection'),
                         ('repair', 'Repair'), ('accident', 'Accident Repair'),
                         ('recall', 'Recall'), ('service', 'General Service')]

    vehicle = models.ForeignKey('Vehicle', on_delete=models.CASCADE, related_name='maintenance_records')
    maintenance_type = models.CharField(max_length=30, choices=MAINTENANCE_TYPES)
    description = models.TextField()
    service_date = models.DateField()
    odometer_at_service = models.IntegerField(default=0)
    cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    technician = models.CharField(max_length=200, blank=True)
    service_provider = models.CharField(max_length=200, blank=True)
    parts_used = models.JSONField(default=list)
    status = models.CharField(max_length=20, default='completed')
    next_service_km = models.IntegerField(null=True, blank=True)
    next_service_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    document_path = models.CharField(max_length=500, blank=True)
    created_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vehicle_maintenance_records'
        ordering = ['-service_date']

    def __str__(self):
        return f"{self.vehicle.registration_plate} - {self.maintenance_type} on {self.service_date}"

    def get_document(self):
        if self.document_path:
            with open(f"./documents/maintenance/{self.document_path}", 'rb') as f:
                return f.read()
        return None


class MaintenanceSchedule(models.Model):
    vehicle = models.ForeignKey('Vehicle', on_delete=models.CASCADE, related_name='maintenance_schedules')
    maintenance_type = models.CharField(max_length=30)
    interval_km = models.IntegerField(default=0)
    interval_days = models.IntegerField(default=0)
    next_due_date = models.DateField(null=True, blank=True)
    next_due_km = models.IntegerField(default=0)
    last_service_date = models.DateField(null=True, blank=True)
    last_service_km = models.IntegerField(default=0)
    is_mandatory = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vehicle_maintenance_schedules'
        ordering = ['next_due_date']

    def __str__(self):
        return f"{self.vehicle.registration_plate} - {self.maintenance_type} due {self.next_due_date}"

    def is_overdue(self):
        from django.utils import timezone
        if self.next_due_date:
            return timezone.now().date() > self.next_due_date
        return False
