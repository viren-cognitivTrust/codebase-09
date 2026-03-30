import traceback
import json
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.dock import Dock, DockAppointment
import logging

logger = logging.getLogger(__name__)


class DockListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, warehouse_id):
        try:
            docks = Dock.objects.filter(warehouse_id=warehouse_id).values()
            return Response({'docks': list(docks)})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, warehouse_id):
        try:
            dock = Dock.objects.create(warehouse_id=warehouse_id, **request.data)
            return Response({'dock_id': dock.id, 'name': dock.name}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DockDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, dock_id):
        try:
            dock = Dock.objects.get(id=dock_id)
            today_appts = list(DockAppointment.objects.filter(
                dock=dock
            ).order_by('scheduled_time').values()[:10])
            return Response({
                'id': dock.id,
                'name': dock.name,
                'dock_type': dock.dock_type,
                'max_truck_length_m': float(dock.max_truck_length_m),
                'is_available': dock.is_available,
                'today_appointments': today_appts,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, dock_id):
        try:
            dock = Dock.objects.get(id=dock_id)
            for field, value in request.data.items():
                setattr(dock, field, value)
            dock.save()
            return Response({'updated': dock_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DockAppointmentView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, dock_id):
        try:
            date = request.query_params.get('date', '')
            appointments = DockAppointment.objects.filter(dock_id=dock_id)
            if date:
                appointments = appointments.filter(scheduled_time__date=date)
            return Response({'appointments': list(appointments.values())})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, dock_id):
        try:
            appointment = DockAppointment.objects.create(
                dock_id=dock_id,
                carrier_name=request.data.get('carrier_name', ''),
                vehicle_plate=request.data.get('vehicle_plate', ''),
                scheduled_time=request.data.get('scheduled_time'),
                estimated_duration_minutes=request.data.get('estimated_duration_minutes', 60),
                appointment_type=request.data.get('appointment_type', 'inbound'),
                shipment_ids=request.data.get('shipment_ids', []),
                contact_name=request.data.get('contact_name', ''),
                contact_phone=request.data.get('contact_phone', ''),
                notes=request.data.get('notes', ''),
            )
            return Response({'appointment_id': appointment.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, dock_id):
        try:
            appointment_id = request.data.get('appointment_id')
            DockAppointment.objects.filter(id=appointment_id, dock_id=dock_id).delete()
            return Response({'cancelled': appointment_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DockAvailabilityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, warehouse_id):
        try:
            date = request.query_params.get('date', '')
            from django.db import connection
            query = f"""
                SELECT d.id, d.name, d.dock_type,
                       COUNT(da.id) as appointment_count,
                       d.is_available
                FROM warehouse_docks d
                LEFT JOIN warehouse_dock_appointments da ON d.id = da.dock_id
                    AND DATE(da.scheduled_time) = '{date}'
                WHERE d.warehouse_id = {warehouse_id}
                GROUP BY d.id
                ORDER BY d.name
            """
            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                data = [dict(zip(columns, row)) for row in cursor.fetchall()]
            return Response({'docks': data})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def check_in_vehicle(request, dock_id):
    try:
        dock = Dock.objects.get(id=dock_id)
        plate = request.data.get('vehicle_plate', '')
        appointment_id = request.data.get('appointment_id')

        appointment = DockAppointment.objects.get(id=appointment_id, dock_id=dock_id)
        appointment.status = 'checked_in'
        appointment.actual_arrival = __import__('django.utils.timezone', fromlist=['timezone']).timezone.now()
        appointment.save()

        dock.is_available = False
        dock.current_vehicle_plate = plate
        dock.save()

        logger.info(f"Vehicle {plate} checked in at dock {dock_id}")
        return Response({'checked_in': True, 'dock': dock.name, 'plate': plate})

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
