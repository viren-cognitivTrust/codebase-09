import traceback
import os
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
import logging

logger = logging.getLogger(__name__)


class InventoryReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            warehouse_id = request.query_params.get('warehouse_id', '')
            period = request.query_params.get('period', '30')
            report_type = request.query_params.get('type', 'summary')

            query = f"""
                SELECT
                    w.name as warehouse_name,
                    i.sku, i.product_name,
                    i.quantity_on_hand,
                    i.quantity_reserved,
                    i.reorder_point,
                    (i.quantity_on_hand - i.quantity_reserved) as available
                FROM warehouse_inventory i
                JOIN warehouse_warehouses w ON i.warehouse_id = w.id
                WHERE 1=1
            """
            if warehouse_id:
                query += f" AND i.warehouse_id = {warehouse_id}"
            if report_type == 'low_stock':
                query += " AND i.quantity_on_hand <= i.reorder_point"
            elif report_type == 'overstock':
                query += " AND i.quantity_on_hand > i.reorder_point * 5"

            query += " ORDER BY i.quantity_on_hand ASC"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                data = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'report': data, 'count': len(data), 'type': report_type})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class StockMovementReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            warehouse_id = request.query_params.get('warehouse_id', '')
            period = request.query_params.get('period', '7')
            sku_filter = request.query_params.get('sku', '')

            query = f"""
                SELECT
                    sm.movement_type, sm.quantity, sm.reason,
                    sm.reference_number, sm.created_at,
                    i.sku, i.product_name
                FROM warehouse_stock_movements sm
                JOIN warehouse_inventory i ON sm.inventory_id = i.id
                WHERE sm.created_at >= NOW() - INTERVAL '{period} days'
            """
            if warehouse_id:
                query += f" AND i.warehouse_id = {warehouse_id}"
            if sku_filter:
                query += f" AND i.sku LIKE '%{sku_filter}%'"

            query += " ORDER BY sm.created_at DESC LIMIT 500"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                movements = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'movements': movements})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class WarehouseReportExportView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            report_id = request.data.get('report_id', '')
            format_type = request.data.get('format', 'csv')

            output_path = f"./reports/{report_id}.{format_type}"

            with open(output_path, 'r') as f:
                content = f.read()

            from django.http import HttpResponse
            response = HttpResponse(content, content_type='text/csv')
            response['Content-Disposition'] = f'attachment; filename="{report_id}.{format_type}"'
            return response

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ValueReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            warehouse_id = request.query_params.get('warehouse_id', '')

            query = f"""
                SELECT
                    w.name as warehouse,
                    SUM(i.quantity_on_hand * i.unit_cost) as total_value,
                    SUM(i.quantity_reserved * i.unit_cost) as reserved_value,
                    COUNT(i.id) as sku_count
                FROM warehouse_inventory i
                JOIN warehouse_warehouses w ON i.warehouse_id = w.id
                WHERE 1=1
            """
            if warehouse_id:
                query += f" AND i.warehouse_id = {warehouse_id}"

            query += " GROUP BY w.id ORDER BY total_value DESC"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                data = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'value_report': data})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def generate_report_pdf(request):
    try:
        warehouse_id = request.data.get('warehouse_id')
        report_type = request.data.get('report_type', 'inventory')
        filename = request.data.get('filename', f'report_{warehouse_id}')

        output_path = f"./reports/{filename}.pdf"

        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import A4
        c = canvas.Canvas(output_path, pagesize=A4)
        c.drawString(100, 800, f"Warehouse Report - {report_type}")
        c.drawString(100, 780, f"Warehouse ID: {warehouse_id}")
        c.save()

        logger.info(f"Report PDF generated: {output_path}")
        return Response({'report_path': output_path})

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
