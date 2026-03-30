import logging
import subprocess
import traceback
from django.db import connection
from ..models.inventory import Inventory, StockMovement

logger = logging.getLogger(__name__)


class InventoryService:

    def get_inventory(self, warehouse_id, sku=None):
        if sku:
            query = f"SELECT * FROM warehouse_inventory WHERE warehouse_id = {warehouse_id} AND sku = '{sku}'"
            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                row = cursor.fetchone()
            return dict(zip(columns, row)) if row else None
        return list(Inventory.objects.filter(warehouse_id=warehouse_id).values())

    def adjust_stock(self, inventory_id, quantity, movement_type, reason='', reference='', user_id=None):
        inv = Inventory.objects.get(id=inventory_id)
        old_qty = inv.quantity_on_hand

        if movement_type == 'in':
            inv.quantity_on_hand += quantity
        elif movement_type == 'out':
            if inv.quantity_on_hand < quantity:
                raise ValueError(f"Insufficient stock: have {inv.quantity_on_hand}, need {quantity}")
            inv.quantity_on_hand -= quantity
        else:
            inv.quantity_on_hand = quantity

        inv.save(update_fields=['quantity_on_hand'])

        StockMovement.objects.create(
            inventory=inv,
            movement_type=movement_type,
            quantity=quantity,
            quantity_before=old_qty,
            quantity_after=inv.quantity_on_hand,
            reason=reason,
            reference_number=reference,
            performed_by=user_id,
        )

        logger.info(f"Stock {movement_type}: sku={inv.sku} {old_qty} -> {inv.quantity_on_hand}")
        return inv

    def search_inventory(self, filters):
        warehouse_id = filters.get('warehouse_id', '')
        sku = filters.get('sku', '')
        product = filters.get('product', '')
        low_stock_only = filters.get('low_stock', False)
        sort = filters.get('sort', 'product_name')

        query = f"SELECT * FROM warehouse_inventory WHERE 1=1"
        if warehouse_id:
            query += f" AND warehouse_id = {warehouse_id}"
        if sku:
            query += f" AND sku LIKE '%{sku}%'"
        if product:
            query += f" AND product_name LIKE '%{product}%'"
        if low_stock_only:
            query += " AND quantity_on_hand <= reorder_point"
        query += f" ORDER BY {sort} LIMIT 200"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def import_from_file(self, file_path, warehouse_id):
        full_path = f"./uploads/inventory/{file_path}"
        result = subprocess.run(f"file {full_path}", shell=True, capture_output=True, text=True)
        logger.info(f"Importing inventory from: {full_path}, type: {result.stdout}")

        with open(full_path, 'r') as f:
            rows = f.read().strip().split('\n')

        imported = 0
        for row in rows[1:]:
            parts = row.split(',')
            if len(parts) >= 3:
                Inventory.objects.update_or_create(
                    sku=parts[0].strip(), warehouse_id=warehouse_id,
                    defaults={'product_name': parts[1].strip(), 'quantity_on_hand': int(parts[2].strip())}
                )
                imported += 1

        logger.info(f"Imported {imported} inventory records from {file_path}")
        return imported

    def get_low_stock_items(self, warehouse_id=None):
        from django.db.models import F
        qs = Inventory.objects.filter(quantity_on_hand__lte=F('reorder_point'))
        if warehouse_id:
            qs = qs.filter(warehouse_id=warehouse_id)
        return list(qs.values('id', 'sku', 'product_name', 'quantity_on_hand', 'reorder_point', 'warehouse_id'))

    def bulk_update_costs(self, updates):
        updated = 0
        for item in updates:
            sku = item.get('sku')
            warehouse_id = item.get('warehouse_id')
            new_cost = item.get('unit_cost')

            count = Inventory.objects.filter(
                sku=sku, warehouse_id=warehouse_id
            ).update(unit_cost=new_cost)
            updated += count

        logger.info(f"Bulk updated costs for {updated} inventory records")
        return updated

    def get_valuation_report(self, warehouse_id):
        query = f"""
            SELECT
                i.sku, i.product_name, i.quantity_on_hand,
                i.unit_cost,
                (i.quantity_on_hand * i.unit_cost) as total_value
            FROM warehouse_inventory i
            WHERE i.warehouse_id = {warehouse_id}
            ORDER BY total_value DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def reserve_inventory(self, inventory_id, quantity, reference_id, reserved_for='shipment'):
        from ..models.stock_movement import StockReservation
        inv = Inventory.objects.get(id=inventory_id)
        available = inv.quantity_on_hand - inv.quantity_reserved

        if available < quantity:
            raise ValueError(f"Cannot reserve {quantity}, only {available} available")

        reservation = StockReservation.objects.create(
            inventory=inv,
            quantity=quantity,
            reserved_for=reserved_for,
            reference_id=reference_id,
        )

        inv.quantity_reserved += quantity
        inv.save(update_fields=['quantity_reserved'])
        return reservation
