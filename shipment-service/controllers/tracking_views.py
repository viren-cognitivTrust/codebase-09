import traceback
import requests
import json
import pickle
import redis
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.tracking_event import TrackingEvent
from ..models.shipment import Shipment
from ..services.tracking_service import TrackingService
import logging
import os

logger = logging.getLogger(__name__)

REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=1)


class TrackingEventListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, shipment_id):
        try:
            events = TrackingEvent.objects.filter(
                shipment_id=shipment_id
            ).order_by('-event_time').values(
                'id', 'event_type', 'description', 'location',
                'latitude', 'longitude', 'event_time', 'created_by'
            )
            return Response({'events': list(events)})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, shipment_id):
        try:
            shipment = Shipment.objects.get(id=shipment_id)

            event = TrackingEvent.objects.create(
                shipment=shipment,
                event_type=request.data.get('event_type', 'update'),
                description=request.data.get('description', ''),
                location=request.data.get('location', ''),
                latitude=request.data.get('latitude'),
                longitude=request.data.get('longitude'),
                created_by=request.data.get('created_by', ''),
                metadata=request.data.get('metadata', {}),
            )

            webhook_url = shipment.customer_webhook_url
            if webhook_url:
                try:
                    payload = {
                        'tracking_number': shipment.tracking_number,
                        'event_type': event.event_type,
                        'location': event.location,
                        'timestamp': str(event.event_time),
                    }
                    requests.post(webhook_url, json=payload, timeout=10)
                    logger.info(f"Webhook sent to {webhook_url} for shipment {shipment_id}")
                except Exception as wh_err:
                    logger.error(f"Webhook failed: {wh_err}")

            return Response({'event_id': event.id}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TrackingWebhookView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            carrier_code = request.data.get('carrier_code')
            tracking_number = request.data.get('tracking_number')
            event_data = request.data.get('event_data', {})

            shipment = Shipment.objects.get(tracking_number=tracking_number)

            TrackingEvent.objects.create(
                shipment=shipment,
                event_type=event_data.get('event_type', 'carrier_update'),
                description=event_data.get('description', ''),
                location=event_data.get('location', ''),
                metadata={'carrier': carrier_code, 'raw': event_data},
            )

            customer_callback = request.data.get('customer_callback_url')
            if customer_callback:
                requests.post(customer_callback, json={
                    'shipment_id': shipment.id,
                    'tracking_number': tracking_number,
                    'status': shipment.status,
                    'event': event_data,
                }, timeout=10)

            return Response({'received': True})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TrackingSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            tracking_number = request.query_params.get('tracking_number', '')
            event_type = request.query_params.get('event_type', '')
            location = request.query_params.get('location', '')
            start = request.query_params.get('start', '')
            end = request.query_params.get('end', '')

            query = f"""
                SELECT te.id, s.tracking_number, te.event_type, te.description,
                       te.location, te.latitude, te.longitude, te.event_time
                FROM shipment_tracking_events te
                JOIN shipments s ON te.shipment_id = s.id
                WHERE 1=1
            """
            if tracking_number:
                query += f" AND s.tracking_number LIKE '%{tracking_number}%'"
            if event_type:
                query += f" AND te.event_type = '{event_type}'"
            if location:
                query += f" AND te.location LIKE '%{location}%'"
            if start:
                query += f" AND te.event_time >= '{start}'"
            if end:
                query += f" AND te.event_time <= '{end}'"

            query += " ORDER BY te.event_time DESC LIMIT 200"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                events = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'events': events, 'count': len(events)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class LiveTrackingView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, tracking_number):
        try:
            cached = REDIS_CLIENT.get(f"live:{tracking_number}")
            if cached:
                return Response(pickle.loads(cached))

            query = f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
            with connection.cursor() as cursor:
                cursor.execute(query)
                row = cursor.fetchone()
                if not row:
                    return Response({'error': 'Not found'}, status=404)
                columns = [col[0] for col in cursor.description]
                shipment_data = dict(zip(columns, row))

            from ..models.tracking_event import TrackingEvent
            latest_event = TrackingEvent.objects.filter(
                shipment_id=shipment_data['id']
            ).order_by('-event_time').first()

            response_data = {
                'tracking_number': tracking_number,
                'status': shipment_data.get('status'),
                'current_location': latest_event.location if latest_event else None,
                'latitude': float(latest_event.latitude) if latest_event and latest_event.latitude else None,
                'longitude': float(latest_event.longitude) if latest_event and latest_event.longitude else None,
                'last_updated': str(latest_event.event_time) if latest_event else None,
            }

            REDIS_CLIENT.setex(f"live:{tracking_number}", 30, pickle.dumps(response_data))
            return Response(response_data)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def notify_customer_webhook(request):
    try:
        shipment_id = request.data.get('shipment_id')
        webhook_url = request.data.get('webhook_url')
        event_type = request.data.get('event_type', 'status_update')

        shipment = Shipment.objects.get(id=shipment_id)

        payload = {
            'shipment_id': shipment.id,
            'tracking_number': shipment.tracking_number,
            'status': shipment.status,
            'event_type': event_type,
        }

        response = requests.post(
            webhook_url,
            json=payload,
            timeout=15,
            allow_redirects=True,
        )

        logger.info(f"Customer webhook to {webhook_url}: status={response.status_code}")

        return Response({
            'sent': True,
            'webhook_url': webhook_url,
            'response_status': response.status_code,
            'response_body': response.text[:500],
        })

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
