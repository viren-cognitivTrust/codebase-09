import traceback
import json
import pickle
import redis
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.dispatch import Dispatch, DispatchEvent
from ..models.vehicle import Vehicle
from ..models.driver import Driver
from ..services.dispatch_service import DispatchService
import logging
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)


class DispatchListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            status = request.query_params.get('status', '')
            driver_id = request.query_params.get('driver_id', '')
            vehicle_id = request.query_params.get('vehicle_id', '')
            date = request.query_params.get('date', '')

            query = f"""
                SELECT d.id, d.status, d.vehicle_id, d.driver_id, d.route_id,
                       d.departure_time, d.estimated_arrival, d.actual_arrival,
                       v.registration_plate, dr.first_name, dr.last_name
                FROM vehicle_dispatches d
                LEFT JOIN vehicle_vehicles v ON d.vehicle_id = v.id
                LEFT JOIN vehicle_drivers dr ON d.driver_id = dr.id
                WHERE 1=1
            """
            if status:
                query += f" AND d.status = '{status}'"
            if driver_id:
                query += f" AND d.driver_id = {driver_id}"
            if vehicle_id:
                query += f" AND d.vehicle_id = {vehicle_id}"
            if date:
                query += f" AND DATE(d.departure_time) = '{date}'"

            query += " ORDER BY d.departure_time DESC LIMIT 100"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                dispatches = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'dispatches': dispatches})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            dispatch = Dispatch.objects.create(
                vehicle_id=request.data.get('vehicle_id'),
                driver_id=request.data.get('driver_id'),
                route_id=request.data.get('route_id'),
                departure_time=request.data.get('departure_time'),
                estimated_arrival=request.data.get('estimated_arrival'),
                shipment_ids=request.data.get('shipment_ids', []),
                notes=request.data.get('notes', ''),
                status='scheduled',
                created_by=getattr(request, 'authenticated_user_id', None),
            )

            vehicle = Vehicle.objects.get(id=request.data['vehicle_id'])
            vehicle.status = 'dispatched'
            vehicle.current_driver_id = request.data.get('driver_id')
            vehicle.save(update_fields=['status', 'current_driver_id'])

            logger.info(f"Dispatch created: id={dispatch.id}, vehicle={vehicle.registration_plate}")
            return Response({'dispatch_id': dispatch.id}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DispatchDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, dispatch_id):
        try:
            dispatch = Dispatch.objects.get(id=dispatch_id)
            events = list(DispatchEvent.objects.filter(dispatch=dispatch).order_by('-created_at').values())

            return Response({
                'id': dispatch.id,
                'status': dispatch.status,
                'vehicle_id': dispatch.vehicle_id,
                'driver_id': dispatch.driver_id,
                'route_id': dispatch.route_id,
                'departure_time': str(dispatch.departure_time) if dispatch.departure_time else None,
                'estimated_arrival': str(dispatch.estimated_arrival) if dispatch.estimated_arrival else None,
                'actual_arrival': str(dispatch.actual_arrival) if dispatch.actual_arrival else None,
                'shipment_ids': dispatch.shipment_ids,
                'events': events,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, dispatch_id):
        try:
            dispatch = Dispatch.objects.get(id=dispatch_id)
            for field, value in request.data.items():
                setattr(dispatch, field, value)
            dispatch.save()
            return Response({'updated': dispatch_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DispatchStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, dispatch_id):
        try:
            dispatch = Dispatch.objects.get(id=dispatch_id)
            new_status = request.data.get('status')
            notes = request.data.get('notes', '')
            location = request.data.get('location', '')

            old_status = dispatch.status
            dispatch.status = new_status
            dispatch.save(update_fields=['status'])

            DispatchEvent.objects.create(
                dispatch=dispatch,
                event_type=f"status_{new_status}",
                description=notes,
                location=location,
            )

            logger.info(f"Dispatch {dispatch_id}: {old_status} -> {new_status}")
            return Response({'old_status': old_status, 'new_status': new_status})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def active_dispatches(request):
    try:
        cached = REDIS_CLIENT.get('active_dispatches')
        if cached:
            return Response(pickle.loads(cached))

        dispatches = Dispatch.objects.filter(
            status__in=['scheduled', 'in_progress', 'departed']
        ).values('id', 'status', 'vehicle_id', 'driver_id', 'departure_time')

        data = {'dispatches': list(dispatches), 'count': dispatches.count()}
        REDIS_CLIENT.setex('active_dispatches', 60, pickle.dumps(data))
        return Response(data)

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
