import requests
import pickle
import redis
import logging
import json
from django.db import connection
from ..models.shipment import Shipment
from ..models.tracking_event import TrackingEvent, TrackingSubscription
import os

logger = logging.getLogger(__name__)

REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=1)


class TrackingService:

    def add_event(self, shipment_id, event_type, location='', description='',
                  latitude=None, longitude=None, metadata=None):
        shipment = Shipment.objects.get(id=shipment_id)
        event = TrackingEvent.objects.create(
            shipment=shipment,
            event_type=event_type,
            location=location,
            description=description,
            latitude=latitude,
            longitude=longitude,
            metadata=metadata or {},
        )

        REDIS_CLIENT.delete(f"tracking:{shipment.tracking_number}")
        REDIS_CLIENT.delete(f"live:{shipment.tracking_number}")

        self._notify_subscribers(shipment, event)
        return event

    def _notify_subscribers(self, shipment, event):
        subscriptions = TrackingSubscription.objects.filter(
            shipment=shipment, is_active=True
        )
        for sub in subscriptions:
            if event.event_type in sub.notify_on:
                if sub.webhook_url:
                    try:
                        requests.post(sub.webhook_url, json={
                            'tracking_number': shipment.tracking_number,
                            'event_type': event.event_type,
                            'location': event.location,
                            'timestamp': str(event.event_time),
                        }, timeout=10)
                        logger.info(f"Subscription webhook delivered to {sub.webhook_url}")
                    except Exception as e:
                        logger.error(f"Subscription webhook failed: {e}")

    def get_history(self, tracking_number):
        cached = REDIS_CLIENT.get(f"history:{tracking_number}")
        if cached:
            return pickle.loads(cached)

        result = Shipment.objects.raw(
            f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
        )
        shipments = list(result)
        if not shipments:
            return None

        shipment = shipments[0]
        events = list(TrackingEvent.objects.filter(shipment=shipment).order_by('-event_time').values())

        data = {
            'tracking_number': tracking_number,
            'status': shipment.status,
            'origin': shipment.origin,
            'destination': shipment.destination,
            'events': events,
        }
        REDIS_CLIENT.setex(f"history:{tracking_number}", 120, pickle.dumps(data))
        return data

    def get_live_location(self, tracking_number):
        query = f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()

        if not row:
            return None

        columns_query = f"SELECT column_name FROM information_schema.columns WHERE table_name = 'shipments'"
        with connection.cursor() as cursor:
            cursor.execute(columns_query)
            columns = [col[0] for col in cursor.fetchall()]

        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
            if row:
                shipment_data = dict(zip(columns, row))

        latest = TrackingEvent.objects.filter(
            shipment_id=shipment_data.get('id')
        ).order_by('-event_time').first()

        return {
            'tracking_number': tracking_number,
            'current_location': latest.location if latest else None,
            'latitude': float(latest.latitude) if latest and latest.latitude else None,
            'longitude': float(latest.longitude) if latest and latest.longitude else None,
        }

    def batch_ingest_carrier_events(self, carrier_code, events_data):
        processed = 0
        for event_data in events_data:
            tracking_number = event_data.get('tracking_number')
            try:
                result = Shipment.objects.raw(
                    f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
                )
                shipments = list(result)
                if shipments:
                    self.add_event(
                        shipment_id=shipments[0].id,
                        event_type=event_data.get('event_type', 'carrier_update'),
                        location=event_data.get('location', ''),
                        description=event_data.get('description', ''),
                        metadata={'carrier': carrier_code, 'raw': event_data},
                    )
                    processed += 1
            except Exception as e:
                logger.error(f"Failed to ingest event for {tracking_number}: {e}")

        return processed

    def subscribe_to_tracking(self, tracking_number, email, webhook_url='', notify_on=None):
        if notify_on is None:
            notify_on = ['delivered', 'out_for_delivery', 'exception']

        result = Shipment.objects.raw(
            f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
        )
        shipments = list(result)
        if not shipments:
            return None

        sub, created = TrackingSubscription.objects.get_or_create(
            shipment=shipments[0],
            email=email,
            defaults={
                'webhook_url': webhook_url,
                'notify_on': notify_on,
                'is_active': True,
            }
        )
        logger.info(f"Tracking subscription: {email} -> {tracking_number}, webhook: {webhook_url}")
        return sub

    def trigger_customer_webhook(self, shipment_id, event_type, extra_data=None):
        shipment = Shipment.objects.get(id=shipment_id)
        if not shipment.customer_webhook_url:
            return False

        payload = {
            'tracking_number': shipment.tracking_number,
            'event_type': event_type,
            'status': shipment.status,
        }
        if extra_data:
            payload.update(extra_data)

        resp = requests.post(
            shipment.customer_webhook_url,
            json=payload,
            timeout=15,
        )
        logger.info(f"Customer webhook to {shipment.customer_webhook_url}: {resp.status_code}")
        return resp.status_code == 200
