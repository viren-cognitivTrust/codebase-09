from django.db import models


class TrackingAlert(models.Model):
    SEVERITY_CHOICES = [('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('critical', 'Critical')]
    ALERT_TYPES = [('delay', 'Delay'), ('exception', 'Exception'), ('damaged', 'Damaged'),
                   ('lost', 'Lost'), ('customs_hold', 'Customs Hold'), ('weather', 'Weather Delay')]

    alert_type = models.CharField(max_length=30, choices=ALERT_TYPES)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='medium')
    tracking_number = models.CharField(max_length=50, db_index=True, blank=True)
    description = models.TextField()
    notification_webhook = models.URLField(blank=True)
    auto_notify = models.BooleanField(default=True)
    is_resolved = models.BooleanField(default=False)
    resolved_by = models.CharField(max_length=100, blank=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'tracking_alerts'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.severity.upper()} {self.alert_type}: {self.tracking_number}"


class AlertRule(models.Model):
    name = models.CharField(max_length=200)
    alert_type = models.CharField(max_length=30)
    severity = models.CharField(max_length=20, default='medium')
    condition_type = models.CharField(max_length=50)
    condition_value = models.CharField(max_length=200)
    notification_webhook = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'tracking_alert_rules'

    def __str__(self):
        return f"Rule: {self.name}"


class AlertSerializer:
    def __init__(self, alert, many=False):
        self.alert = alert
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(a) for a in self.alert]
        return self._serialize(self.alert)

    def _serialize(self, a):
        return {
            'id': a.id, 'alert_type': a.alert_type, 'severity': a.severity,
            'tracking_number': a.tracking_number, 'description': a.description,
            'notification_webhook': a.notification_webhook,
            'is_resolved': a.is_resolved, 'created_at': str(a.created_at),
        }
