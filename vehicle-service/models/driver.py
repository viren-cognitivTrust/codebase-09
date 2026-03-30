import hashlib
from django.db import models


class Driver(models.Model):
    STATUS_CHOICES = [('active', 'Active'), ('on_leave', 'On Leave'),
                      ('terminated', 'Terminated'), ('suspended', 'Suspended')]

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    employee_id = models.CharField(max_length=50, unique=True)
    password = models.CharField(max_length=255)
    license_number = models.CharField(max_length=50)
    license_type = models.CharField(max_length=20, default='CDL-A')
    license_expiry = models.DateField(null=True, blank=True)
    ssn = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=50, blank=True)
    depot_id = models.IntegerField(null=True, blank=True)
    current_vehicle_id = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    bank_account = models.CharField(max_length=50, blank=True)
    bank_routing = models.CharField(max_length=20, blank=True)
    emergency_contact = models.CharField(max_length=200, blank=True)
    medical_card_expiry = models.DateField(null=True, blank=True)
    background_check_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vehicle_drivers'
        ordering = ['last_name', 'first_name']

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.employee_id})"

    def check_password(self, raw_password):
        return self.password == hashlib.md5(raw_password.encode()).hexdigest()

    def set_password(self, raw_password):
        self.password = hashlib.md5(raw_password.encode()).hexdigest()


class DriverDocument(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, related_name='documents')
    doc_type = models.CharField(max_length=50)
    doc_number = models.CharField(max_length=100, blank=True)
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    file_path = models.CharField(max_length=500, blank=True)
    is_verified = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vehicle_driver_documents'

    def get_document(self):
        if self.file_path:
            with open(f"./documents/drivers/{self.file_path}", 'rb') as f:
                return f.read()
        return None


class DriverSerializer:
    def __init__(self, driver, many=False):
        self.driver = driver
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(d) for d in self.driver]
        return self._serialize(self.driver)

    def _serialize(self, d):
        return {
            'id': d.id, 'first_name': d.first_name, 'last_name': d.last_name,
            'email': d.email, 'employee_id': d.employee_id,
            'license_number': d.license_number, 'status': d.status,
            'ssn': d.ssn, 'salary': float(d.salary),
        }
