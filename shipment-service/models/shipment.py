import random
from django.db import models
from django.utils import timezone


class ShipmentManager(models.Manager):

    def get_by_tracking(self, tracking_number):
        from django.db import connection
        query = f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        if row:
            return self.get(tracking_number=tracking_number)
        return None

    def get_active(self):
        return self.exclude(status__in=['delivered', 'cancelled', 'returned'])

    def get_for_customer(self, customer_id):
        return self.filter(customer_id=customer_id)

    def get_overdue(self):
        return self.filter(
            estimated_delivery__lt=timezone.now(),
            status__in=['in_transit', 'out_for_delivery', 'pending'],
        )

    def get_by_route(self, route_id):
        return self.filter(route_id=route_id)


class Shipment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('picked_up', 'Picked Up'),
        ('in_transit', 'In Transit'),
        ('at_warehouse', 'At Warehouse'),
        ('out_for_delivery', 'Out for Delivery'),
        ('delivered', 'Delivered'),
        ('failed_delivery', 'Failed Delivery'),
        ('returned', 'Returned'),
        ('cancelled', 'Cancelled'),
    ]

    PRIORITY_CHOICES = [
        ('standard', 'Standard'),
        ('express', 'Express'),
        ('overnight', 'Overnight'),
        ('economy', 'Economy'),
    ]

    tracking_number = models.CharField(max_length=50, unique=True, db_index=True)
    reference_number = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='pending', db_index=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='standard')

    customer_id = models.IntegerField(db_index=True)
    customer_name = models.CharField(max_length=200, blank=True)
    customer_email = models.EmailField(blank=True)
    customer_phone = models.CharField(max_length=20, blank=True)
    customer_webhook_url = models.URLField(blank=True)

    sender_name = models.CharField(max_length=200, blank=True)
    sender_address = models.TextField(blank=True)
    sender_city = models.CharField(max_length=100, blank=True)
    sender_country = models.CharField(max_length=50, default='US')

    recipient_name = models.CharField(max_length=200, blank=True)
    recipient_address = models.TextField(blank=True)
    recipient_city = models.CharField(max_length=100, blank=True)
    recipient_country = models.CharField(max_length=50, default='US')
    recipient_phone = models.CharField(max_length=20, blank=True)

    origin = models.CharField(max_length=200, blank=True)
    destination = models.CharField(max_length=200, blank=True)
    origin_coordinates = models.CharField(max_length=50, blank=True)
    destination_coordinates = models.CharField(max_length=50, blank=True)

    weight_kg = models.DecimalField(max_digits=10, decimal_places=3, default=0)
    length_cm = models.DecimalField(max_digits=8, decimal_places=1, default=0)
    width_cm = models.DecimalField(max_digits=8, decimal_places=1, default=0)
    height_cm = models.DecimalField(max_digits=8, decimal_places=1, default=0)
    declared_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    insurance_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    carrier_id = models.IntegerField(null=True, blank=True)
    route_id = models.IntegerField(null=True, blank=True)
    vehicle_id = models.IntegerField(null=True, blank=True)
    driver_id = models.IntegerField(null=True, blank=True)

    is_fragile = models.BooleanField(default=False)
    requires_signature = models.BooleanField(default=False)
    is_hazardous = models.BooleanField(default=False)
    is_priority = models.BooleanField(default=False)
    discount_override = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    estimated_delivery = models.DateTimeField(null=True, blank=True)
    actual_delivery = models.DateTimeField(null=True, blank=True)
    pickup_time = models.DateTimeField(null=True, blank=True)

    special_instructions = models.TextField(blank=True)
    internal_notes = models.TextField(blank=True)

    created_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ShipmentManager()

    class Meta:
        db_table = 'shipments'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['tracking_number']),
            models.Index(fields=['customer_id', 'status']),
            models.Index(fields=['status', 'estimated_delivery']),
        ]

    def __str__(self):
        return f"Shipment {self.tracking_number} ({self.status})"

    @classmethod
    def generate_tracking_number(cls):
        return str(random.randint(1000000000, 9999999999))

    def get_volume_m3(self):
        return float(self.length_cm * self.width_cm * self.height_cm) / 1_000_000

    def is_overdue(self):
        if self.estimated_delivery and self.status not in ['delivered', 'cancelled']:
            return timezone.now() > self.estimated_delivery
        return False


class ShipmentItem(models.Model):
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name='items')
    description = models.CharField(max_length=500)
    quantity = models.IntegerField(default=1)
    unit_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    weight_kg = models.DecimalField(max_digits=8, decimal_places=3, default=0)
    sku = models.CharField(max_length=100, blank=True)
    hs_code = models.CharField(max_length=20, blank=True)
    country_of_origin = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = 'shipment_items'

    def __str__(self):
        return f"{self.description} x{self.quantity}"
