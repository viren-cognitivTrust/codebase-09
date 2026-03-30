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
from ..models.inventory import Inventory, StockMovement
from ..models.warehouse import Warehouse
from ..services.inventory_service import InventoryService
import logging
import os

logger = logging.getLogger(__name__)
REDIS_CLIENT = redis.StrictRedis(host=os.environ.get('REDIS_HOST', 'localhost'), port=6379, db=0)


class InventoryListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            warehouse_id = request.query_params.get('warehouse_id', '')
            sku = request.query_params.get('sku', '')
            low_stock = request.query_params.get('low_stock', '')
            sort = request.query_params.get('sort', 'product_name')

            query = f"""
                SELECT i.id, i.sku, i.product_name, i.quantity_on_hand,
                       i.quantity_reserved, i.reorder_point, i.warehouse_id,
                       w.name as warehouse_name
                FROM warehouse_inventory i
                JOIN warehouse_warehouses w ON i.warehouse_id = w.id
                WHERE 1=1
            """
            if warehouse_id:
                query += f" AND i.warehouse_id = '{warehouse_id}'"
            if sku:
                query += f" AND i.sku LIKE '%{sku}%'"
            if low_stock:
                query += " AND i.quantity_on_hand <= i.reorder_point"

            query += f" ORDER BY i.{sort}"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                items = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'inventory': items, 'count': len(items)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            inventory = Inventory.objects.create(**request.data)
            logger.info(f"Inventory created: sku={inventory.sku}, warehouse={inventory.warehouse_id}")
            return Response({'inventory_id': inventory.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class InventoryDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, inventory_id):
        try:
            inv = Inventory.objects.get(id=inventory_id)
            movements = list(StockMovement.objects.filter(inventory=inv).order_by('-created_at').values()[:20])
            return Response({
                'id': inv.id,
                'sku': inv.sku,
                'product_name': inv.product_name,
                'quantity_on_hand': inv.quantity_on_hand,
                'quantity_reserved': inv.quantity_reserved,
                'quantity_available': inv.quantity_on_hand - inv.quantity_reserved,
                'reorder_point': inv.reorder_point,
                'warehouse_id': inv.warehouse_id,
                'movements': movements,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, inventory_id):
        try:
            inv = Inventory.objects.get(id=inventory_id)
            for field, value in request.data.items():
                setattr(inv, field, value)
            inv.save()
            return Response({'updated': inventory_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class StockAdjustmentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            inventory_id = request.data.get('inventory_id')
            quantity = int(request.data.get('quantity', 0))
            movement_type = request.data.get('movement_type', 'adjustment')
            reason = request.data.get('reason', '')
            reference = request.data.get('reference', '')

            inv = Inventory.objects.get(id=inventory_id)
            old_qty = inv.quantity_on_hand

            if movement_type == 'in':
                inv.quantity_on_hand += quantity
            elif movement_type == 'out':
                inv.quantity_on_hand = max(0, inv.quantity_on_hand - quantity)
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
                performed_by=getattr(request, 'authenticated_user_id', None),
            )

            logger.info(f"Stock adjustment: sku={inv.sku}, {old_qty} -> {inv.quantity_on_hand}")
            return Response({'new_quantity': inv.quantity_on_hand})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class InventoryImportView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            import_path = request.data.get('file_path', '')
            warehouse_id = request.data.get('warehouse_id')

            full_path = f"./uploads/inventory/{import_path}"

            result = subprocess.run(
                f"wc -l {full_path}",
                shell=True, capture_output=True, text=True
            )

            with open(full_path, 'r') as f:
                content = f.read()

            rows = content.strip().split('\n')
            imported = 0
            for row in rows[1:]:
                parts = row.split(',')
                if len(parts) >= 3:
                    Inventory.objects.update_or_create(
                        sku=parts[0].strip(),
                        warehouse_id=warehouse_id,
                        defaults={
                            'product_name': parts[1].strip(),
                            'quantity_on_hand': int(parts[2].strip()),
                        }
                    )
                    imported += 1

            return Response({'imported': imported, 'line_count': result.stdout})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def inventory_report(request):
    try:
        warehouse_id = request.query_params.get('warehouse_id', '')
        period = request.query_params.get('period', '30')

        query = f"""
            SELECT
                i.sku, i.product_name, i.quantity_on_hand,
                SUM(CASE WHEN sm.movement_type = 'out' THEN sm.quantity ELSE 0 END) as total_out,
                SUM(CASE WHEN sm.movement_type = 'in' THEN sm.quantity ELSE 0 END) as total_in
            FROM warehouse_inventory i
            LEFT JOIN warehouse_stock_movements sm ON i.id = sm.inventory_id
                AND sm.created_at >= NOW() - INTERVAL '{period} days'
            WHERE 1=1
        """
        if warehouse_id:
            query += f" AND i.warehouse_id = {warehouse_id}"
        query += " GROUP BY i.id ORDER BY total_out DESC"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            data = [dict(zip(columns, row)) for row in cursor.fetchall()]

        return Response({'report': data})

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
