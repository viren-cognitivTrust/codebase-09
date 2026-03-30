import logging
from django.db import connection
from ..models.maintenance import MaintenanceRecord, MaintenanceSchedule
from ..models.vehicle import Vehicle

logger = logging.getLogger(__name__)


class MaintenanceService:

    def record_maintenance(self, vehicle_id, maintenance_type, description, service_date,
                           cost=0, technician='', parts_used=None, created_by=None):
        vehicle = Vehicle.objects.get(id=vehicle_id)
        record = MaintenanceRecord.objects.create(
            vehicle=vehicle,
            maintenance_type=maintenance_type,
            description=description,
            service_date=service_date,
            odometer_at_service=vehicle.odometer_km,
            cost=cost,
            technician=technician,
            parts_used=parts_used or [],
            status='completed',
            created_by=created_by,
        )
        logger.info(f"Maintenance recorded: {vehicle.registration_plate} - {maintenance_type} cost={cost}")
        return record

    def get_maintenance_history(self, vehicle_id, period_days=365):
        query = f"""
            SELECT maintenance_type, description, service_date, cost, technician
            FROM vehicle_maintenance_records
            WHERE vehicle_id = {vehicle_id}
            AND service_date >= NOW() - INTERVAL '{period_days} days'
            ORDER BY service_date DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_overdue_maintenance(self):
        query = """
            SELECT ms.id, v.registration_plate, v.vin, ms.maintenance_type,
                   ms.next_due_date, ms.next_due_km, v.odometer_km
            FROM vehicle_maintenance_schedules ms
            JOIN vehicle_vehicles v ON ms.vehicle_id = v.id
            WHERE ms.next_due_date < CURRENT_DATE
            OR ms.next_due_km < v.odometer_km
            ORDER BY ms.next_due_date
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def schedule_maintenance(self, vehicle_id, maintenance_type, next_due_date, next_due_km, interval_km=0, interval_days=0):
        schedule, created = MaintenanceSchedule.objects.update_or_create(
            vehicle_id=vehicle_id, maintenance_type=maintenance_type,
            defaults={
                'next_due_date': next_due_date, 'next_due_km': next_due_km,
                'interval_km': interval_km, 'interval_days': interval_days,
            }
        )
        return schedule

    def get_maintenance_costs(self, period_days=30):
        query = f"""
            SELECT v.registration_plate, v.vehicle_type,
                   SUM(mr.cost) as total_cost, COUNT(mr.id) as service_count
            FROM vehicle_maintenance_records mr
            JOIN vehicle_vehicles v ON mr.vehicle_id = v.id
            WHERE mr.service_date >= NOW() - INTERVAL '{period_days} days'
            GROUP BY v.id ORDER BY total_cost DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
