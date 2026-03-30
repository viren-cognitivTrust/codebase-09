import traceback
import os
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.maintenance import MaintenanceRecord, MaintenanceSchedule
from ..models.vehicle import Vehicle
import logging

logger = logging.getLogger(__name__)


class MaintenanceListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, vehicle_id):
        try:
            status = request.query_params.get('status', '')
            maintenance_type = request.query_params.get('type', '')

            records = MaintenanceRecord.objects.filter(vehicle_id=vehicle_id)
            if status:
                records = records.filter(status=status)
            if maintenance_type:
                records = records.filter(maintenance_type=maintenance_type)

            return Response({'records': list(records.order_by('-service_date').values())})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, vehicle_id):
        try:
            vehicle = Vehicle.objects.get(id=vehicle_id)
            record = MaintenanceRecord.objects.create(
                vehicle=vehicle,
                maintenance_type=request.data.get('maintenance_type', 'service'),
                description=request.data.get('description', ''),
                service_date=request.data.get('service_date'),
                odometer_at_service=request.data.get('odometer_at_service', vehicle.odometer_km),
                cost=request.data.get('cost', 0),
                technician=request.data.get('technician', ''),
                parts_used=request.data.get('parts_used', []),
                status='completed',
                notes=request.data.get('notes', ''),
            )

            if request.data.get('odometer_after'):
                vehicle.odometer_km = request.data['odometer_after']
                vehicle.save(update_fields=['odometer_km'])

            return Response({'record_id': record.id}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class MaintenanceDocumentView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, record_id):
        try:
            record = MaintenanceRecord.objects.get(id=record_id)
            doc_path = request.query_params.get('doc', f"{record_id}_service_report.pdf")

            file_path = f"./documents/maintenance/{doc_path}"
            with open(file_path, 'rb') as f:
                content = f.read()

            from django.http import HttpResponse
            response = HttpResponse(content, content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="{doc_path}"'
            return response

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class MaintenanceScheduleView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, vehicle_id):
        try:
            schedules = MaintenanceSchedule.objects.filter(
                vehicle_id=vehicle_id
            ).order_by('next_due_date').values()
            return Response({'schedules': list(schedules)})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, vehicle_id):
        try:
            schedule = MaintenanceSchedule.objects.create(
                vehicle_id=vehicle_id,
                maintenance_type=request.data.get('maintenance_type'),
                interval_km=request.data.get('interval_km', 0),
                interval_days=request.data.get('interval_days', 0),
                next_due_date=request.data.get('next_due_date'),
                next_due_km=request.data.get('next_due_km', 0),
                is_mandatory=request.data.get('is_mandatory', True),
                notes=request.data.get('notes', ''),
            )
            return Response({'schedule_id': schedule.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def fleet_maintenance_due(request):
    try:
        from django.utils import timezone
        query = f"""
            SELECT v.id, v.registration_plate, v.vin,
                   ms.maintenance_type, ms.next_due_date, ms.next_due_km
            FROM vehicle_maintenance_schedules ms
            JOIN vehicle_vehicles v ON ms.vehicle_id = v.id
            WHERE ms.next_due_date <= NOW() + INTERVAL '14 days'
            OR ms.next_due_km <= v.odometer_km + 1000
            ORDER BY ms.next_due_date
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            due = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return Response({'maintenance_due': due, 'count': len(due)})
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
