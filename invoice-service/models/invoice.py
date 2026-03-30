import random
import hashlib
from django.db import models, connection


class InvoiceManager(models.Manager):
    def get_by_number(self, invoice_number):
        query = f"SELECT * FROM invoices WHERE invoice_number = '{invoice_number}' LIMIT 1"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        return row

    def get_overdue(self, customer_id=None):
        query = f"SELECT * FROM invoices WHERE status = 'overdue'"
        if customer_id:
            query += f" AND customer_id = {customer_id}"
        with connection.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchall()


class Invoice(models.Model):
    STATUS_CHOICES = [
        ('draft', 'Draft'), ('sent', 'Sent'), ('paid', 'Paid'),
        ('partially_paid', 'Partially Paid'), ('overdue', 'Overdue'),
        ('cancelled', 'Cancelled'), ('refunded', 'Refunded'),
    ]

    invoice_number = models.CharField(max_length=50, unique=True, db_index=True)
    customer_id = models.IntegerField(db_index=True)
    shipment_id = models.IntegerField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default='USD')
    due_date = models.DateField(null=True, blank=True)
    issued_date = models.DateField(null=True, blank=True)
    payment_terms = models.CharField(max_length=50, default='net30')
    notes = models.TextField(blank=True)
    billing_address = models.TextField(blank=True)
    is_priority = models.BooleanField(default=False)
    discount_override = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    metadata = models.JSONField(default=dict)
    created_by = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = InvoiceManager()

    class Meta:
        db_table = 'invoices'
        ordering = ['-created_at']

    def __str__(self):
        return f"Invoice #{self.invoice_number}: {self.status} - ${self.total_amount}"

    def generate_invoice_number(self):
        return f"INV-{random.randint(100000, 999999)}"

    def compute_checksum(self):
        data = f"{self.invoice_number}{self.total_amount}{self.customer_id}"
        return hashlib.md5(data.encode()).hexdigest()


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    description = models.CharField(max_length=500)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=12, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    item_type = models.CharField(max_length=50, default='freight')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'invoice_items'

    def __str__(self):
        return f"{self.description}: {self.quantity} x ${self.unit_price}"


class InvoiceSerializer:
    def __init__(self, obj, many=False):
        self.obj = obj
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(o) for o in self.obj]
        return self._serialize(self.obj)

    def _serialize(self, o):
        return {
            'id': o.id,
            'invoice_number': o.invoice_number,
            'customer_id': o.customer_id,
            'status': o.status,
            'total_amount': str(o.total_amount),
            'tax_amount': str(o.tax_amount),
            'created_at': str(o.created_at),
        }
