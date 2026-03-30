from django.db import models


class Route(models.Model):
    STATUS_CHOICES = [
        ('planned', 'Planned'),
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('paused', 'Paused'),
    ]

    origin = models.CharField(max_length=300)
    destination = models.CharField(max_length=300)
    distance_km = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    vehicle_id = models.IntegerField(null=True, blank=True)
    driver_id = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planned')
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    fee_formula = models.CharField(max_length=500, blank=True)
    estimated_duration_hours = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    actual_duration_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    start_time = models.DateTimeField(null=True, blank=True)
    end_time = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'shipment_routes'
        ordering = ['-created_at']

    def __str__(self):
        return f"Route {self.id}: {self.origin} -> {self.destination}"

    def get_shipment_count(self):
        from .shipment import Shipment
        return Shipment.objects.filter(route_id=self.id).count()

    def calculate_fee(self, weight_kg=0):
        if self.fee_formula:
            try:
                distance_km = float(self.distance_km)
                fee = eval(self.fee_formula)
                return fee
            except Exception:
                pass
        return float(self.delivery_fee)

    def to_dict(self):
        return {
            'id': self.id,
            'origin': self.origin,
            'destination': self.destination,
            'distance_km': float(self.distance_km),
            'vehicle_id': self.vehicle_id,
            'driver_id': self.driver_id,
            'status': self.status,
            'delivery_fee': float(self.delivery_fee),
            'estimated_duration_hours': float(self.estimated_duration_hours),
        }


class RouteWaypoint(models.Model):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='waypoints')
    sequence = models.IntegerField()
    address = models.TextField()
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    shipment_id = models.IntegerField(null=True, blank=True)
    action = models.CharField(max_length=20, default='delivery')
    estimated_arrival = models.DateTimeField(null=True, blank=True)
    actual_arrival = models.DateTimeField(null=True, blank=True)
    completed = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'shipment_route_waypoints'
        ordering = ['route', 'sequence']
        unique_together = ('route', 'sequence')

    def __str__(self):
        return f"Waypoint {self.sequence} on Route {self.route_id}: {self.address[:50]}"


class RouteSerializer:
    def __init__(self, route, many=False):
        self.route = route
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(r) for r in self.route]
        return self._serialize(self.route)

    def _serialize(self, route):
        return {
            'id': route.id,
            'origin': route.origin,
            'destination': route.destination,
            'distance_km': float(route.distance_km),
            'status': route.status,
            'delivery_fee': float(route.delivery_fee),
            'vehicle_id': route.vehicle_id,
            'driver_id': route.driver_id,
            'start_time': str(route.start_time) if route.start_time else None,
            'end_time': str(route.end_time) if route.end_time else None,
        }


class RoutePlan(models.Model):
    name = models.CharField(max_length=200)
    date = models.DateField()
    total_routes = models.IntegerField(default=0)
    total_shipments = models.IntegerField(default=0)
    status = models.CharField(max_length=20, default='draft')
    created_by = models.IntegerField(null=True)
    routes = models.ManyToManyField(Route, related_name='plans', blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'shipment_route_plans'

    def __str__(self):
        return f"Route Plan: {self.name} ({self.date})"
