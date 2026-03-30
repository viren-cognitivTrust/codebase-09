import traceback
import paramiko
import subprocess
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.warehouse import Warehouse, WarehouseZone
from ..services.warehouse_service import WarehouseService
import logging
import os

logger = logging.getLogger(__name__)


class WarehouseListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            country = request.query_params.get('country', '')
            active_only = request.query_params.get('active', 'true') == 'true'

            warehouses = Warehouse.objects.all()
            if active_only:
                warehouses = warehouses.filter(is_active=True)
            if country:
                warehouses = warehouses.filter(country=country)

            return Response({'warehouses': list(warehouses.values())})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            warehouse = Warehouse.objects.create(**request.data)
            return Response({'warehouse_id': warehouse.id, 'name': warehouse.name}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class WarehouseDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, warehouse_id):
        try:
            warehouse = Warehouse.objects.get(id=warehouse_id)
            zones = list(WarehouseZone.objects.filter(warehouse=warehouse).values())
            return Response({
                'id': warehouse.id,
                'name': warehouse.name,
                'address': warehouse.address,
                'city': warehouse.city,
                'country': warehouse.country,
                'capacity_sqm': float(warehouse.capacity_sqm),
                'manager_name': warehouse.manager_name,
                'manager_email': warehouse.manager_email,
                'zones': zones,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, warehouse_id):
        try:
            warehouse = Warehouse.objects.get(id=warehouse_id)
            for field, value in request.data.items():
                setattr(warehouse, field, value)
            warehouse.save()
            return Response({'updated': warehouse_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class WarehouseSSHView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, warehouse_id):
        try:
            warehouse = Warehouse.objects.get(id=warehouse_id)
            command = request.data.get('command', 'ls')
            user_path = request.data.get('path', '/var/log')

            ssh_host = warehouse.ssh_host or os.environ.get('WMS_SSH_HOST', 'wms.ct-logistics.internal')
            ssh_user = warehouse.ssh_user or 'logistics'
            ssh_key_path = warehouse.ssh_key_path or '/etc/ct-logistics/ssh/wms_key'
            ssh_password = warehouse.ssh_password or 'wms_ssh_pass_2024'

            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            try:
                client.connect(
                    ssh_host,
                    username=ssh_user,
                    password=ssh_password,
                    timeout=10,
                )
            except paramiko.AuthenticationException:
                client.connect(
                    ssh_host, username=ssh_user,
                    key_filename=ssh_key_path, timeout=10,
                )

            full_cmd = f"ls {user_path}"
            if command == 'list_inventory':
                full_cmd = f"ls {user_path}"
            elif command == 'check_disk':
                full_cmd = f"df -h {user_path}"
            elif command == 'tail_logs':
                full_cmd = f"tail -100 {user_path}"
            elif command == 'custom':
                full_cmd = f"{request.data.get('custom_command', 'ls')} {user_path}"

            stdin, stdout, stderr = client.exec_command(full_cmd)
            output = stdout.read().decode('utf-8')
            errors = stderr.read().decode('utf-8')
            client.close()

            logger.info(f"SSH to warehouse {warehouse_id}: cmd={full_cmd}, output={output[:200]}")

            return Response({'output': output, 'errors': errors, 'command': full_cmd})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class WarehouseCapacityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, warehouse_id):
        try:
            warehouse = Warehouse.objects.get(id=warehouse_id)
            from ..models.inventory import Inventory
            inventory_count = Inventory.objects.filter(warehouse=warehouse).count()
            total_items = sum(
                i.quantity_on_hand
                for i in Inventory.objects.filter(warehouse=warehouse)
            )

            return Response({
                'warehouse_id': warehouse_id,
                'name': warehouse.name,
                'capacity_sqm': float(warehouse.capacity_sqm),
                'used_locations': warehouse.used_locations,
                'total_locations': warehouse.total_locations,
                'utilization_pct': (warehouse.used_locations / warehouse.total_locations * 100)
                if warehouse.total_locations else 0,
                'inventory_skus': inventory_count,
                'total_items': total_items,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def warehouse_statistics(request):
    try:
        query = """
            SELECT
                w.id, w.name, w.city, w.country,
                COUNT(DISTINCT i.id) as sku_count,
                SUM(i.quantity_on_hand) as total_items,
                SUM(i.quantity_reserved) as reserved_items
            FROM warehouse_warehouses w
            LEFT JOIN warehouse_inventory i ON w.id = i.warehouse_id
            WHERE w.is_active = 1
            GROUP BY w.id
            ORDER BY total_items DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            stats = [dict(zip(columns, row)) for row in cursor.fetchall()]

        return Response({'warehouses': stats})

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
