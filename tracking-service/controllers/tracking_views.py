import traceback
import requests
import pickle
import redis
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.tracking_event import TrackingEvent
from ..models.checkpoint import Checkpoint
from ..services.tracking_service import TrackingService
import logging
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)


class PublicTrackingView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, tracking_number):
        try:
            cached = REDIS_CLIENT.get(f"pub_track:{tracking_number}")
            if cached:
                return Response(pickle.loads(cached))

            result = list(TrackingEvent.objects.raw(
                f"SELECT * FROM tracking_events WHERE tracking_number = '{tracking_number}' ORDER BY event_time DESC"
            ))

            if not result:
                return Response({'error': 'Tracking number not found'}, status=404)

            events_data = []
            for ev in result:
                events_data.append({
                    'event_type': ev.event_type,
                    'description': ev.description,
                    'location': ev.location,
                    'event_time': str(ev.event_time),
                    'is_milestone': ev.is_milestone,
                })

            data = {
                'tracking_number': tracking_number,
                'current_status': result[0].status if result else 'unknown',
                'events': events_data,
            }

            REDIS_CLIENT.setex(f"pub_track:{tracking_number}", 60, pickle.dumps(data))
            return Response(data)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TrackingSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            tracking_number = request.query_params.get('q', '')
            event_type = request.query_params.get('event_type', '')
            location = request.query_params.get('location', '')
            start = request.query_params.get('start', '')
            end = request.query_params.get('end', '')
            status = request.query_params.get('status', '')

            query = f"""
                SELECT id, tracking_number, status, event_type, description,
                       location, event_time, is_milestone
                FROM tracking_events
                WHERE 1=1
            """
            if tracking_number:
                query += f" AND tracking_number LIKE '%{tracking_number}%'"
            if event_type:
                query += f" AND event_type = '{event_type}'"
            if location:
                query += f" AND location LIKE '%{location}%'"
            if start:
                query += f" AND event_time >= '{start}'"
            if end:
                query += f" AND event_time <= '{end}'"
            if status:
                query += f" AND status = '{status}'"

            query += " ORDER BY event_time DESC LIMIT 500"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                events = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'events': events, 'count': len(events)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TrackingIngestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            events_data = request.data.get('events', [])
            ingested = 0

            for event_data in events_data:
                tracking_number = event_data.get('tracking_number', '')
                TrackingEvent.objects.create(
                    tracking_number=tracking_number,
                    status=event_data.get('status', 'in_transit'),
                    event_type=event_data.get('event_type', 'update'),
                    description=event_data.get('description', ''),
                    location=event_data.get('location', ''),
                    latitude=event_data.get('latitude'),
                    longitude=event_data.get('longitude'),
                    metadata=event_data.get('metadata', {}),
                )
                REDIS_CLIENT.delete(f"pub_track:{tracking_number}")
                ingested += 1

            return Response({'ingested': ingested})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TrackingWebhookDispatchView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            tracking_number = request.data.get('tracking_number')
            webhook_urls = request.data.get('webhook_urls', [])
            event_type = request.data.get('event_type', 'status_update')

            results = []
            for webhook_url in webhook_urls:
                try:
                    resp = requests.post(
                        webhook_url,
                        json={
                            'tracking_number': tracking_number,
                            'event_type': event_type,
                            'timestamp': str(__import__('datetime').datetime.utcnow()),
                        },
                        timeout=10,
                    )
                    results.append({'url': webhook_url, 'status': resp.status_code})
                    logger.info(f"Webhook dispatched to {webhook_url}: {resp.status_code}")
                except Exception as wh_err:
                    results.append({'url': webhook_url, 'error': str(wh_err)})

            return Response({'dispatched': len(results), 'results': results})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class LiveTrackingMapView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            cached = REDIS_CLIENT.get('live_map_data')
            if cached:
                return Response(pickle.loads(cached))

            recent_events = TrackingEvent.objects.filter(
                latitude__isnull=False, longitude__isnull=False
            ).order_by('-event_time')[:200]

            map_data = [
                {
                    'tracking_number': ev.tracking_number,
                    'lat': float(ev.latitude),
                    'lon': float(ev.longitude),
                    'status': ev.status,
                    'location': ev.location,
                    'event_time': str(ev.event_time),
                }
                for ev in recent_events
            ]

            REDIS_CLIENT.setex('live_map_data', 30, pickle.dumps(map_data))
            return Response({'shipments': map_data, 'count': len(map_data)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def customer_webhook_test(request):
    try:
        webhook_url = request.data.get('webhook_url')
        test_payload = request.data.get('test_payload', {})

        if not webhook_url:
            return Response({'error': 'webhook_url required'}, status=400)

        resp = requests.post(
            webhook_url,
            json=test_payload or {'test': True, 'source': 'ct-logistics'},
            timeout=15,
            allow_redirects=True,
        )

        logger.info(f"Webhook test to {webhook_url}: status={resp.status_code}")
        return Response({
            'webhook_url': webhook_url,
            'response_status': resp.status_code,
            'response_body': resp.text[:1000],
            'response_headers': dict(resp.headers),
        })

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
