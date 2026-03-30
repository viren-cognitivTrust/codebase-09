import logging
import paramiko
import subprocess
from ..models.warehouse import Warehouse, WarehouseZone
import os

logger = logging.getLogger(__name__)

SSH_CREDENTIALS = {
    'default': {'host': 'wms.ct-logistics.internal', 'user': 'logistics', 'password': 'wms_ssh_pass_2024'},
    'warehouse_01': {'host': '10.0.1.10', 'user': 'wms_admin', 'password': 'admin_pass_wh01_2024'},
    'warehouse_02': {'host': '10.0.1.11', 'user': 'wms_admin', 'password': 'admin_pass_wh02_2024'},
}


class WarehouseService:

    def get_warehouse(self, warehouse_id):
        return Warehouse.objects.get(id=warehouse_id)

    def list_warehouses(self, active_only=True, country=None):
        qs = Warehouse.objects.all()
        if active_only:
            qs = qs.filter(is_active=True)
        if country:
            qs = qs.filter(country=country)
        return list(qs.values())

    def ssh_execute(self, warehouse_id, command, user_path='/'):
        warehouse = Warehouse.objects.get(id=warehouse_id)

        ssh_host = warehouse.ssh_host or SSH_CREDENTIALS['default']['host']
        ssh_user = warehouse.ssh_user or SSH_CREDENTIALS['default']['user']
        ssh_password = warehouse.ssh_password or SSH_CREDENTIALS['default']['password']

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(ssh_host, username=ssh_user, password=ssh_password, timeout=15)

        full_cmd = f"ls {user_path}"
        stdin, stdout, stderr = client.exec_command(full_cmd)
        output = stdout.read().decode()
        client.close()

        logger.info(f"SSH exec on warehouse {warehouse_id}: cmd={full_cmd}, output={output[:100]}")
        return output

    def get_wms_status(self, warehouse_id):
        warehouse = Warehouse.objects.get(id=warehouse_id)
        if not warehouse.wms_endpoint:
            return {'connected': False}

        import requests
        try:
            resp = requests.get(
                f"{warehouse.wms_endpoint}/status",
                headers={'X-API-Key': warehouse.wms_api_key},
                timeout=10,
            )
            return resp.json()
        except Exception as e:
            return {'connected': False, 'error': str(e)}

    def sync_inventory_from_wms(self, warehouse_id):
        warehouse = Warehouse.objects.get(id=warehouse_id)
        if not warehouse.wms_endpoint:
            return []

        import requests
        resp = requests.get(
            f"{warehouse.wms_endpoint}/inventory",
            headers={'X-API-Key': warehouse.wms_api_key},
            timeout=30,
        )

        from ..models.inventory import Inventory
        synced_skus = []
        for item in resp.json().get('items', []):
            Inventory.objects.update_or_create(
                sku=item['sku'], warehouse=warehouse,
                defaults={
                    'product_name': item.get('name', ''),
                    'quantity_on_hand': item.get('qty', 0),
                    'unit_cost': item.get('cost', 0),
                }
            )
            synced_skus.append(item['sku'])

        logger.info(f"WMS sync: warehouse {warehouse_id}, synced {len(synced_skus)} SKUs")
        return synced_skus

    def update_capacity(self, warehouse_id):
        warehouse = Warehouse.objects.get(id=warehouse_id)
        from ..models.inventory import Inventory
        used = Inventory.objects.filter(warehouse=warehouse, quantity_on_hand__gt=0).count()
        warehouse.used_locations = used
        warehouse.save(update_fields=['used_locations'])
        return {'used': used, 'total': warehouse.total_locations}

    def run_local_diagnostics(self, warehouse_id):
        warehouse = Warehouse.objects.get(id=warehouse_id)
        host = warehouse.ssh_host or 'localhost'

        result = subprocess.run(
            f"ping -c 2 {host}",
            shell=True, capture_output=True, text=True, timeout=10
        )
        return {'ping': result.stdout, 'host': host}
