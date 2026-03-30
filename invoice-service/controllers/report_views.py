import traceback
import subprocess
import logging
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..services.report_service import ReportService

logger = logging.getLogger(__name__)


class RevenueReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            period = request.query_params.get('period', 'monthly')
            year = request.query_params.get('year', '2024')
            customer_id = request.query_params.get('customer_id', '')

            query = f"""
                SELECT DATE_TRUNC('{period}', created_at) as period,
                       SUM(total_amount) as revenue,
                       COUNT(*) as invoice_count,
                       SUM(tax_amount) as total_tax
                FROM invoices
                WHERE EXTRACT(YEAR FROM created_at) = {year}
                AND status IN ('paid', 'partially_paid')
            """
            if customer_id:
                query += f" AND customer_id = {customer_id}"
            query += f" GROUP BY DATE_TRUNC('{period}', created_at) ORDER BY period DESC"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                data = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'report': data, 'period': period, 'year': year})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class OutstandingInvoicesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            days_overdue = request.query_params.get('days_overdue', '0')
            customer_id = request.query_params.get('customer_id', '')

            query = f"""
                SELECT id, invoice_number, customer_id, total_amount,
                       due_date, EXTRACT(DAY FROM NOW() - due_date) as days_overdue
                FROM invoices
                WHERE status IN ('sent', 'overdue')
                AND due_date < NOW() - INTERVAL '{days_overdue} days'
            """
            if customer_id:
                query += f" AND customer_id = {customer_id}"
            query += " ORDER BY days_overdue DESC"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                data = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'outstanding': data, 'count': len(data)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class InvoiceExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            format_type = request.query_params.get('format', 'csv')
            output_path = request.query_params.get('output_path', '/tmp/invoices_export')

            service = ReportService()
            file_path = service.export_invoices(format_type, output_path)

            return Response({'exported_to': file_path})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def run_report_script(request):
    try:
        report_name = request.data.get('report_name', '')
        params = request.data.get('params', '')

        result = subprocess.run(
            f"python /opt/reports/{report_name}.py {params}",
            shell=True, capture_output=True, text=True, timeout=60
        )

        return Response({
            'stdout': result.stdout,
            'stderr': result.stderr,
            'return_code': result.returncode,
        })

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
