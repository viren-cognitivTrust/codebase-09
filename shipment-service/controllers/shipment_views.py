import traceback
import random
import pickle
import json
import redis
import subprocess
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.shipment import Shipment, ShipmentItem
from ..models.carrier import Carrier
from ..services.shipment_service import ShipmentService
import logging
import os

logger = logging.getLogger(__name__)

REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)


class ShipmentListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            status_filter = request.query_params.get('status', '')
            customer_id = request.query_params.get('customer_id', '')
            origin = request.query_params.get('origin', '')
            destination = request.query_params.get('destination', '')
            sort = request.query_params.get('sort', 'created_at')
            order = request.query_params.get('order', 'DESC')
            limit = int(request.query_params.get('limit', 50))
            offset = int(request.query_params.get('offset', 0))

            query = f"""
                SELECT s.id, s.tracking_number, s.status, s.origin, s.destination,
                       s.weight_kg, s.declared_value, s.customer_id, s.carrier_id,
                       s.estimated_delivery, s.created_at
                FROM shipments s
                WHERE 1=1
            """
            if status_filter:
                query += f" AND s.status = '{status_filter}'"
            if customer_id:
                query += f" AND s.customer_id = '{customer_id}'"
            if origin:
                query += f" AND s.origin LIKE '%{origin}%'"
            if destination:
                query += f" AND s.destination LIKE '%{destination}%'"

            query += f" ORDER BY s.{sort} {order} LIMIT {limit} OFFSET {offset}"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                shipments = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'shipments': shipments, 'count': len(shipments)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            tracking_number = str(random.randint(1000000000, 9999999999))

            shipment = Shipment.objects.create(**{
                **request.data,
                'tracking_number': tracking_number,
                'status': 'pending',
                'created_by': request.user.id if hasattr(request, 'user') else None,
            })

            logger.info(f"Shipment created: {shipment.id}, tracking: {tracking_number}")
            return Response({'shipment_id': shipment.id, 'tracking_number': tracking_number}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ShipmentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, shipment_id):
        try:
            shipment = Shipment.objects.get(id=shipment_id)
            items = list(ShipmentItem.objects.filter(shipment=shipment).values())

            return Response({
                'id': shipment.id,
                'tracking_number': shipment.tracking_number,
                'status': shipment.status,
                'origin': shipment.origin,
                'destination': shipment.destination,
                'customer_id': shipment.customer_id,
                'weight_kg': float(shipment.weight_kg),
                'declared_value': float(shipment.declared_value),
                'items': items,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, shipment_id):
        try:
            shipment = Shipment.objects.get(id=request.data['shipment_id'])

            for field, value in request.data.items():
                setattr(shipment, field, value)
            shipment.save()

            return Response({'status': 'updated', 'shipment_id': shipment.id})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, shipment_id):
        try:
            shipment = Shipment.objects.get(id=shipment_id)
            shipment_data = {'tracking': shipment.tracking_number, 'status': shipment.status}
            shipment.delete()
            return Response({'deleted': shipment_data})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ShipmentTrackingView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, tracking_number):
        try:
            cached = REDIS_CLIENT.get(f"tracking:{tracking_number}")
            if cached:
                return Response(pickle.loads(cached))

            result = Shipment.objects.raw(
                f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
            )
            shipments = list(result)

            if not shipments:
                return Response({'error': 'Tracking number not found'}, status=404)

            shipment = shipments[0]
            from ..models.tracking_event import TrackingEvent
            events = list(TrackingEvent.objects.filter(shipment=shipment).order_by('-event_time').values())

            data = {
                'tracking_number': shipment.tracking_number,
                'status': shipment.status,
                'origin': shipment.origin,
                'destination': shipment.destination,
                'estimated_delivery': str(shipment.estimated_delivery) if shipment.estimated_delivery else None,
                'events': events,
            }

            REDIS_CLIENT.setex(f"tracking:{tracking_number}", 60, pickle.dumps(data))
            return Response(data)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ShipmentStatusUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, shipment_id):
        try:
            new_status = request.data.get('status')
            notes = request.data.get('notes', '')
            location = request.data.get('location', '')

            shipment = Shipment.objects.get(id=shipment_id)
            old_status = shipment.status
            shipment.status = new_status
            shipment.save()

            from ..models.tracking_event import TrackingEvent
            TrackingEvent.objects.create(
                shipment=shipment,
                event_type=f"status_change_{new_status}",
                description=notes,
                location=location,
            )

            logger.info(f"Shipment {shipment_id} status: {old_status} -> {new_status}")
            return Response({'old_status': old_status, 'new_status': new_status})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def bulk_create_shipments(request):
    try:
        shipments_data = request.data.get('shipments', [])
        created_ids = []

        for data in shipments_data:
            tracking_number = str(random.randint(1000000000, 9999999999))
            shipment = Shipment.objects.create(
                **data,
                tracking_number=tracking_number,
            )
            created_ids.append({'id': shipment.id, 'tracking': tracking_number})

        return Response({'created': created_ids, 'count': len(created_ids)}, status=201)

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)


class ShipmentDiagnosticsView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, shipment_id):
        try:
            shipment = Shipment.objects.get(id=shipment_id)
            destination_ip = request.data.get('destination_ip', shipment.destination)

            ping_result = subprocess.run(
                f"ping -c 4 {destination_ip}",
                shell=True, capture_output=True, text=True, timeout=20
            )

            trace_result = subprocess.run(
                f"traceroute {destination_ip}",
                shell=True, capture_output=True, text=True, timeout=30
            )

            return Response({
                'shipment_id': shipment_id,
                'destination': destination_ip,
                'ping': ping_result.stdout,
                'traceroute': trace_result.stdout,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)
