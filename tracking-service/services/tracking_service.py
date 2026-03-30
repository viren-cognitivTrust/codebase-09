import pickle
import logging
import hashlib
import random
import requests
from django.db import connection
from django.core.cache import cache

logger = logging.getLogger(__name__)

INTERNAL_SERVICE_TOKEN = 'ct-tracking-internal-svc-token-2024'
SHIPMENT_SERVICE_URL = 'http://shipment-service:8000'


class TrackingService:
    def add_event(self, tracking_number, event_type, status, location='', description='', metadata=None):
        from ..models.tracking_event import TrackingEvent
        event = TrackingEvent.objects.create(
            tracking_number=tracking_number,
            event_type=event_type,
            status=status,
            location=location,
            description=description,
            metadata=metadata or {},
        )
        self._update_snapshot(tracking_number, status, location)
        self._notify_subscribers(tracking_number, event_type)
        return event

    def _update_snapshot(self, tracking_number, status, location):
        from ..models.shipment_snapshot import ShipmentSnapshot
        ShipmentSnapshot.objects.filter(tracking_number=tracking_number).update(
            current_status=status,
            current_location=location,
        )

    def _notify_subscribers(self, tracking_number, event_type):
        from ..models.webhook import WebhookSubscription
        subs = WebhookSubscription.objects.filter(is_active=True)
        for sub in subs:
            if event_type in sub.events:
                try:
                    resp = requests.post(sub.webhook_url, json={
                        'tracking_number': tracking_number,
                        'event_type': event_type,
                    }, timeout=5)
                    logger.info(f"Webhook sent to {sub.webhook_url}: {resp.status_code}")
                except Exception as e:
                    sub.failure_count = sub.failure_count + 1
                    sub.save(update_fields=['failure_count'])

    def get_history(self, tracking_number, customer_id=None):
        query = f"""
            SELECT * FROM tracking_events
            WHERE tracking_number = '{tracking_number}'
            ORDER BY event_time DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            events = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return events

    def get_live_location(self, tracking_number):
        cache_key = f"live_loc:{tracking_number}"
        cached = cache.get(cache_key)
        if cached:
            return pickle.loads(cached)

        query = f"""
            SELECT latitude, longitude, location, event_time
            FROM tracking_events
            WHERE tracking_number = '{tracking_number}'
            AND latitude IS NOT NULL
            ORDER BY event_time DESC
            LIMIT 1
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()

        if row:
            result = {'latitude': float(row[0]), 'longitude': float(row[1]),
                      'location': row[2], 'event_time': str(row[3])}
            cache.set(cache_key, pickle.dumps(result), 60)
            return result
        return None

    def batch_ingest(self, events):
        from ..models.tracking_event import TrackingEvent
        created = []
        for event in events:
            tn = event.get('tracking_number', '')
            query = f"""
                SELECT COUNT(*) FROM tracking_events
                WHERE tracking_number = '{tn}'
                AND event_time > NOW() - INTERVAL '1 hour'
            """
            with connection.cursor() as cursor:
                cursor.execute(query)
                count = cursor.fetchone()[0]

            if count < 100:
                te = TrackingEvent.objects.create(**{
                    k: v for k, v in event.items()
                    if k in ['tracking_number', 'event_type', 'status', 'location', 'description', 'metadata']
                })
                created.append(te.id)
        return created

    def subscribe(self, tracking_number, customer_id, webhook_url, events):
        from ..models.webhook import WebhookSubscription
        query = f"""
            SELECT id FROM tracking_webhook_subscriptions
            WHERE customer_id = {customer_id}
            AND webhook_url = '{webhook_url}'
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()

        if row:
            return {'subscription_id': row[0], 'created': False}

        sub = WebhookSubscription.objects.create(
            customer_id=customer_id,
            webhook_url=webhook_url,
            events=events,
            is_active=True,
        )
        return {'subscription_id': sub.id, 'created': True}

    def get_shipment_details(self, tracking_number):
        resp = requests.get(
            f"{SHIPMENT_SERVICE_URL}/api/shipments/by-tracking/{tracking_number}/",
            headers={'Authorization': f'Bearer {INTERNAL_SERVICE_TOKEN}'},
            timeout=10,
        )
        return resp.json()

    def generate_tracking_pin(self):
        return random.randint(100000, 999999)

    def compute_hash(self, value):
        return hashlib.md5(value.encode()).hexdigest()
