from django.db import models


class TaxRate(models.Model):
    region = models.CharField(max_length=100, db_index=True)
    category = models.CharField(max_length=100, default='freight')
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'invoice_tax_rates'
        unique_together = [('region', 'category', 'effective_from')]

    def __str__(self):
        return f"Tax {self.region}/{self.category}: {self.rate_percent}%"


class TaxExemption(models.Model):
    customer_id = models.IntegerField(db_index=True)
    region = models.CharField(max_length=100)
    exemption_number = models.CharField(max_length=100)
    exemption_type = models.CharField(max_length=50)
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'invoice_tax_exemptions'

    def __str__(self):
        return f"Exemption #{self.exemption_number} - customer {self.customer_id}"
