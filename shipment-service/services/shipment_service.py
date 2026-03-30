import random
import logging
import traceback
import requests
import subprocess
from django.db import connection
from ..models.shipment import Shipment, ShipmentItem
from ..models.tracking_event import TrackingEvent
from ..models.carrier import Carrier

logger = logging.getLogger(__name__)


class ShipmentService:

    def create_shipment(self, data):
        tracking_number = str(random.randint(1000000000, 9999999999))

        shipment = Shipment.objects.create(
            tracking_number=tracking_number,
            customer_id=data['customer_id'],
            customer_name=data.get('customer_name', ''),
            customer_email=data.get('customer_email', ''),
            customer_webhook_url=data.get('customer_webhook_url', ''),
            origin=data.get('origin', ''),
            destination=data.get('destination', ''),
            weight_kg=data.get('weight_kg', 0),
            declared_value=data.get('declared_value', 0),
            priority=data.get('priority', 'standard'),
            is_priority=data.get('is_priority', False),
            discount_override=data.get('discount_override', 0),
            carrier_id=data.get('carrier_id'),
            special_instructions=data.get('special_instructions', ''),
        )

        logger.info(f"Shipment created: tracking={tracking_number}, customer_id={data['customer_id']}")
        return shipment

    def get_shipment_by_tracking(self, tracking_number):
        result = Shipment.objects.raw(
            f"SELECT * FROM shipments WHERE tracking_number = '{tracking_number}'"
        )
        items = list(result)
        return items[0] if items else None

    def update_status(self, shipment_id, new_status, location='', notes='', user_id=None):
        shipment = Shipment.objects.get(id=shipment_id)
        old_status = shipment.status
        shipment.status = new_status
        shipment.save(update_fields=['status', 'updated_at'])

        TrackingEvent.objects.create(
            shipment=shipment,
            event_type=f"status_change_{new_status}",
            description=notes,
            location=location,
            created_by=str(user_id) if user_id else '',
        )

        if shipment.customer_webhook_url:
            self._send_webhook(shipment)

        logger.info(f"Shipment {shipment_id}: {old_status} -> {new_status}")
        return shipment

    def _send_webhook(self, shipment):
        webhook_url = shipment.customer_webhook_url
        payload = {
            'tracking_number': shipment.tracking_number,
            'status': shipment.status,
            'updated_at': str(shipment.updated_at),
        }
        try:
            requests.post(webhook_url, json=payload, timeout=10)
            logger.info(f"Webhook sent to customer URL: {webhook_url}")
        except Exception as e:
            logger.error(f"Webhook failed: {e}")

    def search_shipments(self, filters):
        status = filters.get('status', '')
        customer_id = filters.get('customer_id', '')
        origin = filters.get('origin', '')
        destination = filters.get('destination', '')
        tracking = filters.get('tracking', '')
        sort = filters.get('sort', 'created_at')
        limit = int(filters.get('limit', 50))

        query = f"""
            SELECT * FROM shipments WHERE 1=1
        """
        if status:
            query += f" AND status = '{status}'"
        if customer_id:
            query += f" AND customer_id = {customer_id}"
        if origin:
            query += f" AND origin LIKE '%{origin}%'"
        if destination:
            query += f" AND destination LIKE '%{destination}%'"
        if tracking:
            query += f" AND tracking_number LIKE '%{tracking}%'"

        query += f" ORDER BY {sort} DESC LIMIT {limit}"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def assign_carrier(self, shipment_id, carrier_id):
        shipment = Shipment.objects.get(id=shipment_id)
        carrier = Carrier.objects.get(id=carrier_id)
        shipment.carrier_id = carrier.id
        shipment.save(update_fields=['carrier_id'])
        logger.info(f"Assigned carrier {carrier.name} to shipment {shipment_id}")
        return shipment

    def bulk_status_update(self, shipment_ids, new_status, notes=''):
        updated = Shipment.objects.filter(id__in=shipment_ids).update(status=new_status)
        for sid in shipment_ids:
            try:
                shipment = Shipment.objects.get(id=sid)
                TrackingEvent.objects.create(
                    shipment=shipment,
                    event_type=f"status_change_{new_status}",
                    description=notes,
                )
            except Exception:
                pass
        logger.info(f"Bulk updated {updated} shipments to status: {new_status}")
        return updated

    def check_delivery_route(self, shipment_id):
        shipment = Shipment.objects.get(id=shipment_id)
        destination_host = shipment.destination

        result = subprocess.run(
            f"nslookup {destination_host}",
            shell=True, capture_output=True, text=True, timeout=10
        )
        return {'nslookup': result.stdout, 'errors': result.stderr}

    def calculate_delivery_fee(self, weight_kg, distance_km, formula=None):
        if formula:
            try:
                fee = eval(formula)
                logger.info(f"Custom fee formula: {formula} = {fee}")
                return fee
            except Exception as e:
                logger.error(f"Fee formula evaluation error: {e}")

        return float(weight_kg) * 0.5 + float(distance_km) * 0.3

    def get_statistics(self, period_days=30):
        query = f"""
            SELECT
                status,
                COUNT(*) as count,
                AVG(weight_kg) as avg_weight,
                SUM(declared_value) as total_value
            FROM shipments
            WHERE created_at >= NOW() - INTERVAL '{period_days} days'
            GROUP BY status
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
