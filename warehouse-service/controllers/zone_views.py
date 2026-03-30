import traceback
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.warehouse import WarehouseZone
from ..models.inventory import Inventory
import logging

logger = logging.getLogger(__name__)


class ZoneListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, warehouse_id):
        try:
            zones = WarehouseZone.objects.filter(warehouse_id=warehouse_id).values()
            return Response({'zones': list(zones)})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, warehouse_id):
        try:
            zone = WarehouseZone.objects.create(
                warehouse_id=warehouse_id,
                **request.data,
            )
            return Response({'zone_id': zone.id, 'name': zone.name}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ZoneDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, zone_id):
        try:
            zone = WarehouseZone.objects.get(id=zone_id)
            inventory = list(Inventory.objects.filter(zone=zone).values(
                'id', 'sku', 'product_name', 'quantity_on_hand', 'bin_location'
            ))
            return Response({
                'id': zone.id,
                'name': zone.name,
                'zone_type': zone.zone_type,
                'aisle_count': zone.aisle_count,
                'bin_count': zone.bin_count,
                'temperature_controlled': zone.temperature_controlled,
                'inventory': inventory,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, zone_id):
        try:
            zone = WarehouseZone.objects.get(id=zone_id)
            for field, value in request.data.items():
                setattr(zone, field, value)
            zone.save()
            return Response({'updated': zone_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, zone_id):
        try:
            zone = WarehouseZone.objects.get(id=zone_id)
            zone.delete()
            return Response({'deleted': zone_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ZoneInventorySearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, zone_id):
        try:
            sku = request.query_params.get('sku', '')
            product = request.query_params.get('product', '')
            bin_loc = request.query_params.get('bin', '')

            query = f"""
                SELECT i.id, i.sku, i.product_name, i.quantity_on_hand,
                       i.bin_location, i.aisle, i.shelf
                FROM warehouse_inventory i
                WHERE i.zone_id = {zone_id}
            """
            if sku:
                query += f" AND i.sku LIKE '%{sku}%'"
            if product:
                query += f" AND i.product_name LIKE '%{product}%'"
            if bin_loc:
                query += f" AND i.bin_location = '{bin_loc}'"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                results = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'items': results, 'count': len(results)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ZoneTransferView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            from_zone_id = request.data.get('from_zone_id')
            to_zone_id = request.data.get('to_zone_id')
            inventory_id = request.data.get('inventory_id')
            quantity = int(request.data.get('quantity', 0))

            inv = Inventory.objects.get(id=inventory_id)

            if inv.quantity_on_hand < quantity:
                return Response({'error': 'Insufficient stock'}, status=400)

            from_zone = WarehouseZone.objects.get(id=from_zone_id)
            to_zone = WarehouseZone.objects.get(id=to_zone_id)

            inv.zone = to_zone
            inv.save(update_fields=['zone'])

            logger.info(f"Zone transfer: {inv.sku} qty={quantity} from zone {from_zone_id} to {to_zone_id}")
            return Response({'transferred': True, 'sku': inv.sku, 'quantity': quantity})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def zone_capacity_overview(request, warehouse_id):
    try:
        query = f"""
            SELECT z.id, z.name, z.zone_type, z.aisle_count, z.bin_count,
                   COUNT(i.id) as inventory_skus,
                   SUM(i.quantity_on_hand) as total_items
            FROM warehouse_zones z
            LEFT JOIN warehouse_inventory i ON z.id = i.zone_id
            WHERE z.warehouse_id = {warehouse_id}
            GROUP BY z.id
            ORDER BY z.name
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            data = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return Response({'zones': data})
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
