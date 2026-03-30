from django.db import models


class Payment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'), ('processing', 'Processing'),
        ('completed', 'Completed'), ('failed', 'Failed'), ('refunded', 'Refunded'),
    ]

    invoice_id = models.IntegerField(db_index=True)
    customer_id = models.IntegerField(db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default='USD')
    payment_method = models.CharField(max_length=50)
    gateway_transaction_id = models.CharField(max_length=200, blank=True)
    card_last4 = models.CharField(max_length=4, blank=True)
    card_brand = models.CharField(max_length=20, blank=True)
    customer_email = models.EmailField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    failure_reason = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments'
        ordering = ['-created_at']

    def __str__(self):
        return f"Payment #{self.id}: ${self.amount} via {self.payment_method} - {self.status}"


class PaymentGatewayConfig(models.Model):
    gateway_name = models.CharField(max_length=50, unique=True)
    api_key = models.CharField(max_length=500)
    api_secret = models.CharField(max_length=500)
    webhook_secret = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    is_live = models.BooleanField(default=False)
    config_data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'payment_gateway_configs'

    def __str__(self):
        return f"Gateway: {self.gateway_name} ({'live' if self.is_live else 'test'})"
