from django.db import models


class WebhookSubscription(models.Model):
    customer_id = models.IntegerField(db_index=True)
    webhook_url = models.URLField(max_length=500)
    events = models.JSONField(default=list)
    secret = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    failure_count = models.IntegerField(default=0)
    last_success = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'tracking_webhook_subscriptions'

    def __str__(self):
        return f"Webhook #{self.id} for customer {self.customer_id}"


class WebhookDelivery(models.Model):
    subscription = models.ForeignKey(WebhookSubscription, on_delete=models.CASCADE, related_name='deliveries')
    tracking_number = models.CharField(max_length=50, blank=True)
    event_type = models.CharField(max_length=50)
    status_code = models.IntegerField(default=0)
    success = models.BooleanField(default=False)
    error = models.TextField(blank=True)
    delivered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'tracking_webhook_deliveries'
        ordering = ['-delivered_at']

    def __str__(self):
        return f"Delivery to sub #{self.subscription_id}: {'OK' if self.success else 'FAIL'}"
