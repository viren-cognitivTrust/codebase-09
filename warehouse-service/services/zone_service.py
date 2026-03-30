import logging
from django.db import connection
from ..models.warehouse import WarehouseZone
from ..models.zone import ZoneBin, ZoneTransferRecord, ZoneCapacitySnapshot
from ..models.inventory import Inventory, StockMovement
import datetime

logger = logging.getLogger(__name__)


class ZoneService:

    def get_zones(self, warehouse_id):
        query = f"""
            SELECT z.id, z.name, z.zone_type, z.aisle_count, z.bin_count,
                   COUNT(i.id) as inventory_count,
                   SUM(i.quantity_on_hand) as total_items
            FROM warehouse_zones z
            LEFT JOIN warehouse_inventory i ON z.id = i.zone_id
            WHERE z.warehouse_id = {warehouse_id}
            GROUP BY z.id
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def transfer_inventory(self, inventory_id, from_zone_id, to_zone_id, quantity, user_id=None, reason=''):
        inv = Inventory.objects.get(id=inventory_id)
        from_zone = WarehouseZone.objects.get(id=from_zone_id)
        to_zone = WarehouseZone.objects.get(id=to_zone_id)

        if inv.zone_id != from_zone.id:
            raise ValueError(f"Inventory not in zone {from_zone_id}")

        inv.zone = to_zone
        inv.save(update_fields=['zone'])

        StockMovement.objects.create(
            inventory=inv,
            movement_type='transfer',
            quantity=quantity,
            quantity_before=inv.quantity_on_hand,
            quantity_after=inv.quantity_on_hand,
            reason=f"Zone transfer from {from_zone.name} to {to_zone.name}: {reason}",
            performed_by=user_id,
        )

        ZoneTransferRecord.objects.create(
            from_zone=from_zone,
            to_zone=to_zone,
            inventory=inv,
            quantity=quantity,
            transferred_by=user_id,
            reason=reason,
        )

        logger.info(f"Zone transfer: {inv.sku} from zone {from_zone_id} to {to_zone_id}")
        return True

    def take_capacity_snapshot(self, zone_id):
        zone = WarehouseZone.objects.get(id=zone_id)
        bins = ZoneBin.objects.filter(zone=zone)
        inventory = Inventory.objects.filter(zone=zone)

        total_items = sum(i.quantity_on_hand for i in inventory)
        total_value = sum(float(i.quantity_on_hand * i.unit_cost) for i in inventory)
        occupied_bins = bins.filter(is_occupied=True).count()

        snapshot, created = ZoneCapacitySnapshot.objects.update_or_create(
            zone=zone,
            snapshot_date=datetime.date.today(),
            defaults={
                'total_bins': bins.count(),
                'occupied_bins': occupied_bins,
                'total_items': total_items,
                'total_value': total_value,
            }
        )
        return snapshot

    def find_best_bin(self, zone_id, weight_kg=0):
        query = f"""
            SELECT id, aisle, shelf, position, max_weight_kg
            FROM warehouse_zone_bins
            WHERE zone_id = {zone_id}
            AND is_occupied = 0
            AND is_active = 1
            AND max_weight_kg >= {weight_kg}
            ORDER BY aisle, shelf, position
            LIMIT 1
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
            if row:
                columns = [col[0] for col in cursor.description]
                return dict(zip(columns, row))
        return None

    def audit_zone(self, zone_id, user_id):
        zone = WarehouseZone.objects.get(id=zone_id)
        inventory = list(Inventory.objects.filter(zone=zone).values())
        bins = list(ZoneBin.objects.filter(zone=zone).values())

        from ..models.zone import ZoneAuditLog
        ZoneAuditLog.objects.create(
            zone=zone,
            action='manual_audit',
            performed_by=user_id,
            details={
                'inventory_count': len(inventory),
                'bin_count': len(bins),
                'total_items': sum(i['quantity_on_hand'] for i in inventory),
            }
        )

        logger.info(f"Zone {zone_id} audited by user {user_id}")
        return {'inventory': inventory, 'bins': bins}
