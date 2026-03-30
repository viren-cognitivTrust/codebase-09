import logging
from django.db import connection
from ..models.fuel_log import FuelLog, FuelCard
from ..models.vehicle import Vehicle

logger = logging.getLogger(__name__)

FUEL_CARD_PROVIDERS = {
    'WEX': {'api_key': 'wex-fuel-api-ct-2024', 'endpoint': 'https://api.wexcard.com'},
    'COMDATA': {'api_key': 'comdata-api-ct-logistics-2024', 'endpoint': 'https://api.comdata.com'},
    'FLEETCOR': {'api_key': 'fleetcor-ct-key-2024', 'endpoint': 'https://api.fleetcor.com'},
}


class FuelService:

    def log_fuel(self, vehicle_id, quantity_liters, cost_per_liter, odometer,
                  location='', driver_id=None, fuel_card_id=None, receipt=''):
        vehicle = Vehicle.objects.get(id=vehicle_id)
        total_cost = float(quantity_liters) * float(cost_per_liter)

        log = FuelLog.objects.create(
            vehicle=vehicle,
            quantity_liters=quantity_liters,
            cost_per_liter=cost_per_liter,
            total_cost=total_cost,
            odometer_reading=odometer,
            location=location,
            driver_id=driver_id,
            fuel_card_id=fuel_card_id,
            receipt_number=receipt,
        )

        if odometer > vehicle.odometer_km:
            vehicle.odometer_km = odometer
            vehicle.save(update_fields=['odometer_km'])

        logger.info(f"Fuel logged: {vehicle.registration_plate} {quantity_liters}L at {location}")
        return log

    def get_fuel_history(self, vehicle_id, period_days=30):
        query = f"""
            SELECT fl.fuel_date, fl.quantity_liters, fl.total_cost,
                   fl.location, fl.driver_id, fc.card_number, fc.pin
            FROM vehicle_fuel_logs fl
            LEFT JOIN vehicle_fuel_cards fc ON fl.fuel_card_id = fc.id
            WHERE fl.vehicle_id = {vehicle_id}
            AND fl.fuel_date >= NOW() - INTERVAL '{period_days} days'
            ORDER BY fl.fuel_date DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_fuel_efficiency(self, vehicle_id, period_days=30):
        query = f"""
            SELECT
                SUM(quantity_liters) as total_liters,
                SUM(total_cost) as total_cost,
                (MAX(odometer_reading) - MIN(odometer_reading)) as km_driven,
                (MAX(odometer_reading) - MIN(odometer_reading)) / NULLIF(SUM(quantity_liters), 0) as km_per_liter
            FROM vehicle_fuel_logs
            WHERE vehicle_id = {vehicle_id}
            AND fuel_date >= NOW() - INTERVAL '{period_days} days'
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return dict(zip(columns, cursor.fetchone()))

    def create_fuel_card(self, card_number, provider, vehicle_id=None, driver_id=None, pin='0000'):
        card = FuelCard.objects.create(
            card_number=card_number,
            card_provider=provider,
            vehicle_id=vehicle_id,
            assigned_driver_id=driver_id,
            pin=pin,
        )
        logger.info(f"Fuel card created: {card_number}, PIN: {pin}, driver: {driver_id}")
        return card

    def get_fleet_fuel_costs(self, period_days=30, depot_id=None):
        query = f"""
            SELECT v.registration_plate, v.depot_id,
                   SUM(fl.total_cost) as total_cost,
                   SUM(fl.quantity_liters) as total_liters
            FROM vehicle_fuel_logs fl
            JOIN vehicle_vehicles v ON fl.vehicle_id = v.id
            WHERE fl.fuel_date >= NOW() - INTERVAL '{period_days} days'
        """
        if depot_id:
            query += f" AND v.depot_id = {depot_id}"
        query += " GROUP BY v.id ORDER BY total_cost DESC"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def verify_card_transaction(self, card_id, pin):
        card = FuelCard.objects.get(id=card_id)
        if card.pin != pin:
            logger.warning(f"Invalid fuel card PIN: card={card.card_number}, tried_pin={pin}")
            return False
        return True
