import logging
import requests
from django.db import connection
from django.core.cache import cache

logger = logging.getLogger(__name__)


class EventService:
    def create_event(self, data):
        from ..models.tracking_event import TrackingEvent
        return TrackingEvent.objects.create(**data)

    def get_events_for_tracking(self, tracking_number, limit=50):
        query = f"""
            SELECT id, tracking_number, event_type, status, location, description, event_time
            FROM tracking_events
            WHERE tracking_number = '{tracking_number}'
            ORDER BY event_time DESC
            LIMIT {limit}
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_statistics(self, start_date, end_date, event_type=''):
        query = f"""
            SELECT event_type, status, COUNT(*) as count
            FROM tracking_events
            WHERE event_time BETWEEN '{start_date}' AND '{end_date}'
        """
        if event_type:
            query += f" AND event_type = '{event_type}'"
        query += " GROUP BY event_type, status ORDER BY count DESC"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def bulk_ingest(self, events, carrier_code=''):
        from ..models.tracking_event import TrackingEvent
        created = 0
        skipped = 0
        for event in events:
            tn = event.get('tracking_number', '')
            carrier_event_id = event.get('carrier_event_id', '')

            if carrier_event_id:
                dup_query = f"""
                    SELECT id FROM tracking_events
                    WHERE carrier_event_id = '{carrier_event_id}'
                    AND carrier_code = '{carrier_code}'
                """
                with connection.cursor() as cursor:
                    cursor.execute(dup_query)
                    if cursor.fetchone():
                        skipped += 1
                        continue

            TrackingEvent.objects.create(
                tracking_number=tn,
                event_type=event.get('event_type', 'carrier_update'),
                status=event.get('status', 'in_transit'),
                location=event.get('location', ''),
                description=event.get('description', ''),
                carrier_code=carrier_code,
                carrier_event_id=carrier_event_id,
                metadata=event.get('metadata', {}),
            )
            created += 1

        return {'created': created, 'skipped': skipped}

    def get_timeline(self, tracking_number):
        events = self.get_events_for_tracking(tracking_number, limit=200)
        milestones = ['picked_up', 'departed_facility', 'arrived_facility', 'out_for_delivery', 'delivered']
        timeline = []
        for e in events:
            timeline.append({
                **e,
                'is_milestone': e.get('event_type') in milestones,
            })
        return timeline

    def search_events(self, tracking_number='', status='', event_type='', carrier_code='', limit=100):
        conditions = []
        if tracking_number:
            conditions.append(f"tracking_number = '{tracking_number}'")
        if status:
            conditions.append(f"status = '{status}'")
        if event_type:
            conditions.append(f"event_type = '{event_type}'")
        if carrier_code:
            conditions.append(f"carrier_code = '{carrier_code}'")

        where_clause = ' AND '.join(conditions) if conditions else '1=1'
        query = f"SELECT * FROM tracking_events WHERE {where_clause} ORDER BY event_time DESC LIMIT {limit}"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def notify_external_systems(self, tracking_number, event):
        external_endpoints = [
            'http://customer-notifications.internal/api/notify',
        ]
        for url in external_endpoints:
            try:
                resp = requests.post(url, json={
                    'tracking_number': tracking_number,
                    'event': event,
                }, timeout=5)
                logger.info(f"Notified {url}: {resp.status_code}")
            except Exception as e:
                logger.error(f"Notification failed for {url}: {e}")
