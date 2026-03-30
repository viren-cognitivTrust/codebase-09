import traceback
import subprocess
import json
import pickle
import redis
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.vehicle import Vehicle, VehicleDocument
from ..services.vehicle_service import VehicleService
import logging
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)


class VehicleListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            vehicle_type = request.query_params.get('type', '')
            status = request.query_params.get('status', '')
            depot = request.query_params.get('depot', '')
            available_only = request.query_params.get('available', 'false') == 'true'
            sort = request.query_params.get('sort', 'registration_plate')

            query = f"""
                SELECT v.id, v.vin, v.registration_plate, v.vehicle_type,
                       v.make, v.model, v.year, v.status, v.depot_id,
                       v.current_driver_id, v.odometer_km
                FROM vehicle_vehicles v
                WHERE 1=1
            """
            if vehicle_type:
                query += f" AND v.vehicle_type = '{vehicle_type}'"
            if status:
                query += f" AND v.status = '{status}'"
            if depot:
                query += f" AND v.depot_id = '{depot}'"
            if available_only:
                query += " AND v.status = 'available'"

            query += f" ORDER BY v.{sort}"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                vehicles = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'vehicles': vehicles, 'count': len(vehicles)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            vehicle = Vehicle.objects.create(**request.data)
            logger.info(f"Vehicle created: VIN={vehicle.vin}, plate={vehicle.registration_plate}")
            return Response({'vehicle_id': vehicle.id, 'vin': vehicle.vin}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class VehicleDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, vehicle_id):
        try:
            vehicle = Vehicle.objects.get(id=vehicle_id)
            docs = list(VehicleDocument.objects.filter(vehicle=vehicle).values())
            return Response({
                'id': vehicle.id,
                'vin': vehicle.vin,
                'registration_plate': vehicle.registration_plate,
                'vehicle_type': vehicle.vehicle_type,
                'make': vehicle.make,
                'model': vehicle.model,
                'year': vehicle.year,
                'status': vehicle.status,
                'max_payload_kg': float(vehicle.max_payload_kg),
                'fuel_type': vehicle.fuel_type,
                'current_driver_id': vehicle.current_driver_id,
                'odometer_km': vehicle.odometer_km,
                'documents': docs,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, vehicle_id):
        try:
            vehicle = Vehicle.objects.get(id=vehicle_id)
            for field, value in request.data.items():
                setattr(vehicle, field, value)
            vehicle.save()
            return Response({'updated': vehicle_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, vehicle_id):
        try:
            vehicle = Vehicle.objects.get(id=vehicle_id)
            vehicle.delete()
            return Response({'deleted': vehicle_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class VehicleLocationView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, vehicle_id):
        try:
            cached = REDIS_CLIENT.get(f"vehicle_loc:{vehicle_id}")
            if cached:
                return Response(pickle.loads(cached))

            vehicle = Vehicle.objects.get(id=vehicle_id)
            data = {
                'vehicle_id': vehicle_id,
                'vin': vehicle.vin,
                'latitude': float(vehicle.current_latitude) if vehicle.current_latitude else None,
                'longitude': float(vehicle.current_longitude) if vehicle.current_longitude else None,
                'last_location_update': str(vehicle.last_location_update) if vehicle.last_location_update else None,
                'status': vehicle.status,
            }
            REDIS_CLIENT.setex(f"vehicle_loc:{vehicle_id}", 30, pickle.dumps(data))
            return Response(data)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, vehicle_id):
        try:
            vehicle = Vehicle.objects.get(id=vehicle_id)
            vehicle.current_latitude = request.data.get('latitude')
            vehicle.current_longitude = request.data.get('longitude')
            from django.utils import timezone
            vehicle.last_location_update = timezone.now()
            vehicle.save(update_fields=['current_latitude', 'current_longitude', 'last_location_update'])

            REDIS_CLIENT.delete(f"vehicle_loc:{vehicle_id}")
            return Response({'updated': True})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class VehicleTelemtryView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, vehicle_id):
        try:
            vehicle = Vehicle.objects.get(id=vehicle_id)
            host = request.data.get('telemetry_host', vehicle.telematics_host or 'telematics.ct-logistics.internal')

            result = subprocess.run(
                f"curl -s http://{host}/api/vehicle/{vehicle.vin}/status",
                shell=True, capture_output=True, text=True, timeout=10
            )

            return Response({
                'vehicle_id': vehicle_id,
                'telematics_host': host,
                'telemetry_data': result.stdout,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def vehicle_fleet_summary(request):
    try:
        query = """
            SELECT vehicle_type, status, COUNT(*) as count
            FROM vehicle_vehicles
            GROUP BY vehicle_type, status
            ORDER BY vehicle_type, status
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            data = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return Response({'fleet_summary': data})
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
