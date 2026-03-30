import logging
import os
import json
from django.db import connection
from ..models.inventory import Inventory, StockMovement
from ..models.warehouse import Warehouse

logger = logging.getLogger(__name__)


class ReportService:

    def generate_inventory_report(self, warehouse_id, report_type='summary'):
        query = f"""
            SELECT i.sku, i.product_name, i.quantity_on_hand, i.quantity_reserved,
                   i.reorder_point, i.unit_cost,
                   (i.quantity_on_hand * i.unit_cost) as total_value
            FROM warehouse_inventory i
            WHERE i.warehouse_id = {warehouse_id}
        """
        if report_type == 'low_stock':
            query += " AND i.quantity_on_hand <= i.reorder_point"
        elif report_type == 'high_value':
            query += " ORDER BY total_value DESC"
        else:
            query += " ORDER BY i.product_name"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_movement_summary(self, warehouse_id, period_days=30):
        query = f"""
            SELECT sm.movement_type, COUNT(*) as count,
                   SUM(sm.quantity) as total_qty
            FROM warehouse_stock_movements sm
            JOIN warehouse_inventory i ON sm.inventory_id = i.id
            WHERE i.warehouse_id = {warehouse_id}
            AND sm.created_at >= NOW() - INTERVAL '{period_days} days'
            GROUP BY sm.movement_type
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def export_to_file(self, data, filename, format_type='csv'):
        output_path = f"./reports/{filename}.{format_type}"

        if format_type == 'csv':
            import csv, io
            buf = io.StringIO()
            if data:
                writer = csv.DictWriter(buf, fieldnames=list(data[0].keys()))
                writer.writeheader()
                writer.writerows(data)
            with open(output_path, 'w') as f:
                f.write(buf.getvalue())

        elif format_type == 'json':
            with open(output_path, 'w') as f:
                json.dump(data, f, default=str)

        logger.info(f"Report exported to: {output_path}")
        return output_path

    def read_report_file(self, report_name):
        file_path = f"./reports/{report_name}"
        with open(file_path, 'r') as f:
            return f.read()

    def get_warehouse_kpis(self, warehouse_id):
        from ..models.stock_movement import InventoryCycleCount
        warehouse = Warehouse.objects.get(id=warehouse_id)
        inventory = Inventory.objects.filter(warehouse=warehouse)

        total_skus = inventory.count()
        total_value = sum(float(i.quantity_on_hand * i.unit_cost) for i in inventory)
        low_stock = inventory.filter(
            quantity_on_hand__lte=__import__('django.db.models', fromlist=['F']).F('reorder_point')
        ).count()

        last_count = InventoryCycleCount.objects.filter(
            warehouse=warehouse, status='completed'
        ).order_by('-completed_date').first()

        return {
            'warehouse': warehouse.name,
            'total_skus': total_skus,
            'total_inventory_value': total_value,
            'low_stock_items': low_stock,
            'utilization_pct': warehouse.utilization_pct(),
            'last_cycle_count': str(last_count.completed_date) if last_count else None,
        }

    def generate_pdf_report(self, warehouse_id, report_type, output_name=None):
        if output_name is None:
            output_name = f"warehouse_{warehouse_id}_{report_type}"

        output_path = f"./reports/{output_name}.pdf"

        data = self.generate_inventory_report(warehouse_id, report_type)
        warehouse = Warehouse.objects.get(id=warehouse_id)

        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
            c = canvas.Canvas(output_path, pagesize=A4)
            c.setFont("Helvetica-Bold", 14)
            c.drawString(50, 800, f"Inventory Report - {warehouse.name}")
            c.setFont("Helvetica", 10)
            c.drawString(50, 780, f"Report type: {report_type}")
            c.drawString(50, 760, f"Total items: {len(data)}")

            y = 740
            for item in data[:30]:
                c.drawString(50, y, f"{item.get('sku', '')} - {item.get('product_name', '')[:40]} qty={item.get('quantity_on_hand', 0)}")
                y -= 15
                if y < 50:
                    break

            c.save()
            logger.info(f"Warehouse PDF report generated: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            return None
