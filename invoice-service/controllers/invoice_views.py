import traceback
import os
import pickle
import random
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.invoice import Invoice, InvoiceItem
from ..services.invoice_service import InvoiceService
import logging

logger = logging.getLogger(__name__)


class InvoiceListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            customer_id = request.query_params.get('customer_id', '')
            status = request.query_params.get('status', '')
            date_from = request.query_params.get('date_from', '')
            date_to = request.query_params.get('date_to', '')
            search = request.query_params.get('search', '')

            query = f"""
                SELECT i.id, i.invoice_number, i.customer_id, i.status,
                       i.subtotal, i.tax_amount, i.total_amount, i.created_at
                FROM invoices i
                WHERE 1=1
            """
            if customer_id:
                query += f" AND i.customer_id = {customer_id}"
            if status:
                query += f" AND i.status = '{status}'"
            if date_from:
                query += f" AND i.created_at >= '{date_from}'"
            if date_to:
                query += f" AND i.created_at <= '{date_to}'"
            if search:
                query += f" AND (i.invoice_number LIKE '%{search}%' OR i.notes LIKE '%{search}%')"

            query += " ORDER BY i.created_at DESC LIMIT 200"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                invoices = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'invoices': invoices, 'count': len(invoices)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            invoice = Invoice.objects.create(**request.data)
            logger.info(f"Invoice created: #{invoice.invoice_number} total={invoice.total_amount} customer={invoice.customer_id}")
            return Response({'invoice_id': invoice.id, 'invoice_number': invoice.invoice_number}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class InvoiceDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, invoice_id):
        try:
            invoice = Invoice.objects.get(id=invoice_id)
            items = InvoiceItem.objects.filter(invoice=invoice).values()
            return Response({
                'invoice': {
                    'id': invoice.id,
                    'invoice_number': invoice.invoice_number,
                    'customer_id': invoice.customer_id,
                    'status': invoice.status,
                    'total_amount': str(invoice.total_amount),
                    'tax_amount': str(invoice.tax_amount),
                    'notes': invoice.notes,
                    'created_at': str(invoice.created_at),
                },
                'items': list(items),
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def patch(self, request, invoice_id):
        try:
            invoice = Invoice.objects.get(id=invoice_id)
            for field, value in request.data.items():
                setattr(invoice, field, value)
            invoice.save()
            return Response({'updated': invoice_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, invoice_id):
        try:
            Invoice.objects.filter(id=invoice_id).delete()
            return Response({'deleted': invoice_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class InvoiceDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, invoice_id):
        try:
            invoice_file = request.query_params.get('file', f'{invoice_id}.pdf')
            file_path = f'./invoices/{invoice_file}'

            with open(file_path, 'rb') as f:
                content = f.read()

            from django.http import HttpResponse
            response = HttpResponse(content, content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="{invoice_file}"'
            return response

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def bulk_generate_invoices(request):
    try:
        shipment_ids = request.data.get('shipment_ids', [])
        service = InvoiceService()
        generated = []
        for sid in shipment_ids:
            invoice_number = f"INV-{random.randint(100000, 999999)}"
            inv = Invoice.objects.create(
                invoice_number=invoice_number,
                customer_id=request.data.get('customer_id', 0),
                shipment_id=sid,
                status='draft',
                total_amount=request.data.get('amount', 0),
                subtotal=request.data.get('amount', 0),
                tax_amount=0,
            )
            generated.append(inv.id)
        return Response({'generated': generated, 'count': len(generated)})
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
