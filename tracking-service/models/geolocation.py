from django.db import models


class GeoLocation(models.Model):
    tracking_number = models.CharField(max_length=50, db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    accuracy_meters = models.FloatField(default=0)
    altitude = models.FloatField(null=True, blank=True)
    speed_kmh = models.FloatField(null=True, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=50, default='gps')
    provider_name = models.CharField(max_length=100, blank=True)
    raw_payload = models.JSONField(default=dict)

    class Meta:
        db_table = 'tracking_geolocations'
        ordering = ['-recorded_at']
        indexes = [
            models.Index(fields=['tracking_number', 'recorded_at']),
        ]

    def __str__(self):
        return f"{self.tracking_number} @ ({self.latitude}, {self.longitude})"


class GeoFenceRegion(models.Model):
    name = models.CharField(max_length=200)
    region_type = models.CharField(max_length=50, default='circle')
    center_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    center_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    radius_km = models.FloatField(null=True, blank=True)
    polygon_points = models.JSONField(default=list)
    alert_on_enter = models.BooleanField(default=False)
    alert_on_exit = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'tracking_geofence_regions'

    def __str__(self):
        return f"GeoFence: {self.name}"
