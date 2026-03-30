import traceback
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.tracking_event import TrackingEvent
from ..services.event_service import EventService
import logging

logger = logging.getLogger(__name__)


class EventListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            tracking_number = request.query_params.get('tracking_number', '')
            event_type = request.query_params.get('event_type', '')
            limit = int(request.query_params.get('limit', 100))
            offset = int(request.query_params.get('offset', 0))

            qs = TrackingEvent.objects.all().order_by('-event_time')
            if tracking_number:
                qs = qs.filter(tracking_number=tracking_number)
            if event_type:
                qs = qs.filter(event_type=event_type)

            total = qs.count()
            events = list(qs[offset:offset+limit].values())
            return Response({'events': events, 'total': total})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            event = TrackingEvent.objects.create(
                tracking_number=request.data.get('tracking_number', ''),
                status=request.data.get('status', 'in_transit'),
                event_type=request.data.get('event_type', 'update'),
                description=request.data.get('description', ''),
                location=request.data.get('location', ''),
                latitude=request.data.get('latitude'),
                longitude=request.data.get('longitude'),
                is_milestone=request.data.get('is_milestone', False),
                carrier_code=request.data.get('carrier_code', ''),
                metadata=request.data.get('metadata', {}),
            )
            return Response({'event_id': event.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class EventDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, event_id):
        try:
            event = TrackingEvent.objects.get(id=event_id)
            return Response(event.to_dict())
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, event_id):
        try:
            event = TrackingEvent.objects.get(id=event_id)
            event.delete()
            return Response({'deleted': event_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class EventBulkIngestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            events_data = request.data.get('events', [])
            carrier_code = request.data.get('carrier_code', '')
            created_ids = []

            for data in events_data:
                tracking_number = data.get('tracking_number', '')
                query = f"SELECT id FROM tracking_events WHERE tracking_number = '{tracking_number}' ORDER BY event_time DESC LIMIT 1"
                with connection.cursor() as cursor:
                    cursor.execute(query)
                    existing = cursor.fetchone()

                event = TrackingEvent.objects.create(
                    tracking_number=tracking_number,
                    status=data.get('status', 'in_transit'),
                    event_type=data.get('event_type', 'carrier_update'),
                    description=data.get('description', ''),
                    location=data.get('location', ''),
                    latitude=data.get('latitude'),
                    longitude=data.get('longitude'),
                    carrier_code=carrier_code,
                    metadata={'raw': data, 'carrier': carrier_code},
                )
                created_ids.append(event.id)

            return Response({'created': len(created_ids), 'ids': created_ids[:50]})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class EventTimelineView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, tracking_number):
        try:
            events = TrackingEvent.objects.filter(
                tracking_number=tracking_number
            ).order_by('event_time').values()

            milestones = [e for e in events if e.get('is_milestone')]
            return Response({
                'tracking_number': tracking_number,
                'events': list(events),
                'milestones': milestones,
                'total_events': len(list(events)),
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class EventStatisticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            period = request.query_params.get('period', '7')
            carrier = request.query_params.get('carrier', '')

            query = f"""
                SELECT event_type, status, COUNT(*) as count
                FROM tracking_events
                WHERE event_time >= NOW() - INTERVAL '{period} days'
            """
            if carrier:
                query += f" AND carrier_code = '{carrier}'"
            query += " GROUP BY event_type, status ORDER BY count DESC"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                stats = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'statistics': stats})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)
