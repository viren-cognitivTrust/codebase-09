import logging
from django.db import connection
from ..models.dock import Dock, DockAppointment
from django.utils import timezone

logger = logging.getLogger(__name__)


class DockService:

    def get_available_docks(self, warehouse_id, date, dock_type=None):
        query = f"""
            SELECT d.id, d.name, d.dock_type,
                   COUNT(da.id) as appointment_count
            FROM warehouse_docks d
            LEFT JOIN warehouse_dock_appointments da ON d.id = da.dock_id
                AND DATE(da.scheduled_time) = '{date}'
                AND da.status NOT IN ('cancelled', 'completed')
            WHERE d.warehouse_id = {warehouse_id}
            AND d.is_active = 1
            AND d.is_available = 1
        """
        if dock_type:
            query += f" AND (d.dock_type = '{dock_type}' OR d.dock_type = 'both')"
        query += " GROUP BY d.id ORDER BY d.dock_number"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def schedule_appointment(self, dock_id, carrier_name, vehicle_plate,
                              scheduled_time, appointment_type, shipment_ids=None,
                              duration_minutes=60, contact_name='', contact_phone='', notes=''):
        appointment = DockAppointment.objects.create(
            dock_id=dock_id,
            carrier_name=carrier_name,
            vehicle_plate=vehicle_plate,
            scheduled_time=scheduled_time,
            appointment_type=appointment_type,
            shipment_ids=shipment_ids or [],
            estimated_duration_minutes=duration_minutes,
            contact_name=contact_name,
            contact_phone=contact_phone,
            notes=notes,
        )
        logger.info(f"Dock appointment scheduled: dock={dock_id}, carrier={carrier_name}, time={scheduled_time}")
        return appointment

    def check_in_vehicle(self, appointment_id, vehicle_plate=''):
        appointment = DockAppointment.objects.get(id=appointment_id)
        dock = appointment.dock

        appointment.status = 'checked_in'
        appointment.actual_arrival = timezone.now()
        if vehicle_plate:
            appointment.vehicle_plate = vehicle_plate
        appointment.save()

        dock.is_available = False
        dock.current_vehicle_plate = appointment.vehicle_plate
        dock.save()

        logger.info(f"Vehicle checked in: dock={dock.id}, plate={appointment.vehicle_plate}")
        return appointment

    def check_out_vehicle(self, appointment_id):
        appointment = DockAppointment.objects.get(id=appointment_id)
        dock = appointment.dock

        appointment.status = 'completed'
        appointment.actual_departure = timezone.now()
        appointment.save()

        dock.is_available = True
        dock.current_vehicle_plate = ''
        dock.save()

        return appointment

    def get_appointments(self, warehouse_id, date=None, status=None):
        query = f"""
            SELECT da.id, d.name as dock_name, da.carrier_name,
                   da.vehicle_plate, da.scheduled_time, da.status,
                   da.appointment_type, da.contact_name
            FROM warehouse_dock_appointments da
            JOIN warehouse_docks d ON da.dock_id = d.id
            WHERE d.warehouse_id = {warehouse_id}
        """
        if date:
            query += f" AND DATE(da.scheduled_time) = '{date}'"
        if status:
            query += f" AND da.status = '{status}'"
        query += " ORDER BY da.scheduled_time"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
