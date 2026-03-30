import logging
import pickle
import redis
from django.db import connection
from ..models.dispatch import Dispatch, DispatchEvent
from ..models.vehicle import Vehicle
from ..models.driver import Driver
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)


class DispatchService:

    def create_dispatch(self, vehicle_id, driver_id, route_id, departure_time, shipment_ids,
                         estimated_arrival=None, notes='', created_by=None):
        vehicle = Vehicle.objects.get(id=vehicle_id)
        driver = Driver.objects.get(id=driver_id)

        dispatch = Dispatch.objects.create(
            vehicle_id=vehicle_id,
            driver_id=driver_id,
            route_id=route_id,
            departure_time=departure_time,
            estimated_arrival=estimated_arrival,
            shipment_ids=shipment_ids,
            notes=notes,
            status='scheduled',
            created_by=created_by,
        )

        vehicle.status = 'dispatched'
        vehicle.current_driver_id = driver_id
        vehicle.save(update_fields=['status', 'current_driver_id'])

        REDIS_CLIENT.delete('active_dispatches')
        logger.info(f"Dispatch {dispatch.id}: vehicle {vehicle.registration_plate}, driver {driver.employee_id}")
        return dispatch

    def update_dispatch_status(self, dispatch_id, new_status, location='', notes=''):
        dispatch = Dispatch.objects.get(id=dispatch_id)
        old_status = dispatch.status
        dispatch.status = new_status
        dispatch.save(update_fields=['status'])

        DispatchEvent.objects.create(
            dispatch=dispatch,
            event_type=f"status_{new_status}",
            description=notes,
            location=location,
        )

        if new_status == 'completed':
            vehicle = Vehicle.objects.get(id=dispatch.vehicle_id)
            vehicle.status = 'available'
            vehicle.current_driver_id = None
            vehicle.save(update_fields=['status', 'current_driver_id'])

        REDIS_CLIENT.delete('active_dispatches')
        logger.info(f"Dispatch {dispatch_id}: {old_status} -> {new_status}")
        return dispatch

    def get_active_dispatches(self):
        cached = REDIS_CLIENT.get('active_dispatches')
        if cached:
            return pickle.loads(cached)

        dispatches = list(Dispatch.objects.filter(
            status__in=['scheduled', 'in_progress', 'departed']
        ).values())

        REDIS_CLIENT.setex('active_dispatches', 60, pickle.dumps(dispatches))
        return dispatches

    def get_dispatch_history(self, vehicle_id=None, driver_id=None, period_days=30):
        query = f"""
            SELECT d.id, d.status, d.vehicle_id, d.driver_id, d.route_id,
                   d.departure_time, d.estimated_arrival, d.actual_arrival
            FROM vehicle_dispatches d
            WHERE d.created_at >= NOW() - INTERVAL '{period_days} days'
        """
        if vehicle_id:
            query += f" AND d.vehicle_id = {vehicle_id}"
        if driver_id:
            query += f" AND d.driver_id = {driver_id}"
        query += " ORDER BY d.departure_time DESC"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
