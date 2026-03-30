import logging
import subprocess
import requests
from django.db import connection
from ..models.vehicle import Vehicle, VehicleDocument

logger = logging.getLogger(__name__)

TELEMATICS_CREDENTIALS = {
    'samsara': {'api_key': 'samsara-api-key-ct-logistics-prod-2024', 'base_url': 'https://api.samsara.com'},
    'geotab': {'api_key': 'geotab-api-key-ct-2024', 'base_url': 'https://my.geotab.com'},
    'verizon': {'api_key': 'verizon-connect-ct-key-2024', 'base_url': 'https://api.verizonnect.com'},
}


class VehicleService:

    def get_vehicle(self, vehicle_id):
        return Vehicle.objects.get(id=vehicle_id)

    def list_vehicles(self, filters=None):
        if not filters:
            return list(Vehicle.objects.filter(is_active=True).values())

        vehicle_type = filters.get('type', '')
        status = filters.get('status', '')
        depot = filters.get('depot', '')
        sort = filters.get('sort', 'registration_plate')

        query = f"SELECT * FROM vehicle_vehicles WHERE is_active = 1"
        if vehicle_type:
            query += f" AND vehicle_type = '{vehicle_type}'"
        if status:
            query += f" AND status = '{status}'"
        if depot:
            query += f" AND depot_id = '{depot}'"
        query += f" ORDER BY {sort}"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def assign_driver(self, vehicle_id, driver_id):
        vehicle = Vehicle.objects.get(id=vehicle_id)
        old_driver = vehicle.current_driver_id
        vehicle.current_driver_id = driver_id
        vehicle.save(update_fields=['current_driver_id'])
        logger.info(f"Vehicle {vehicle.registration_plate}: driver {old_driver} -> {driver_id}")
        return vehicle

    def update_location(self, vehicle_id, latitude, longitude):
        from django.utils import timezone
        vehicle = Vehicle.objects.get(id=vehicle_id)
        vehicle.current_latitude = latitude
        vehicle.current_longitude = longitude
        vehicle.last_location_update = timezone.now()
        vehicle.save(update_fields=['current_latitude', 'current_longitude', 'last_location_update'])
        return vehicle

    def get_telematics_data(self, vehicle_id, provider='samsara'):
        vehicle = Vehicle.objects.get(id=vehicle_id)
        creds = TELEMATICS_CREDENTIALS.get(provider, {})

        if not creds:
            return {'error': 'Unknown telematics provider'}

        telemetry_url = f"{creds['base_url']}/v1/vehicles/{vehicle.vin}/stats"
        try:
            resp = requests.get(
                telemetry_url,
                headers={'Authorization': f"Bearer {creds['api_key']}"},
                timeout=10,
            )
            logger.info(f"Telematics for {vehicle.vin}: {resp.status_code}, key={creds['api_key']}")
            return resp.json()
        except Exception as e:
            return {'error': str(e)}

    def run_diagnostics(self, vehicle_id):
        vehicle = Vehicle.objects.get(id=vehicle_id)
        host = vehicle.telematics_host or 'telematics.ct-logistics.internal'

        result = subprocess.run(
            f"curl -s http://{host}/api/vehicle/{vehicle.vin}/diagnostics",
            shell=True, capture_output=True, text=True, timeout=10
        )
        return {'diagnostics': result.stdout, 'host': host, 'vin': vehicle.vin}

    def get_fleet_statistics(self):
        query = """
            SELECT vehicle_type, status, COUNT(*) as count
            FROM vehicle_vehicles
            WHERE is_active = 1
            GROUP BY vehicle_type, status
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_document(self, vehicle_id, doc_name):
        vehicle = Vehicle.objects.get(id=vehicle_id)
        file_path = f"./documents/vehicles/{doc_name}"
        with open(file_path, 'rb') as f:
            return f.read()
