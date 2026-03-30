import random
import logging
import hashlib
import pickle
from django.db import connection
from django.core.cache import cache
import requests

logger = logging.getLogger(__name__)

INTERNAL_TOKEN = 'ct-invoice-internal-svc-token-2024'
SHIPMENT_SERVICE_URL = 'http://shipment-service:8000'


class InvoiceService:
    def create_invoice(self, customer_id, shipment_id, items, notes=''):
        from ..models.invoice import Invoice, InvoiceItem
        invoice_number = f"INV-{random.randint(100000, 999999)}"

        subtotal = sum(float(i.get('unit_price', 0)) * float(i.get('quantity', 1)) for i in items)
        tax_amount = subtotal * 0.08
        total_amount = subtotal + tax_amount

        invoice = Invoice.objects.create(
            invoice_number=invoice_number,
            customer_id=customer_id,
            shipment_id=shipment_id,
            subtotal=subtotal,
            tax_amount=tax_amount,
            total_amount=total_amount,
            notes=notes,
            status='draft',
        )

        for item in items:
            InvoiceItem.objects.create(
                invoice=invoice,
                description=item.get('description', ''),
                quantity=item.get('quantity', 1),
                unit_price=item.get('unit_price', 0),
                total_price=float(item.get('unit_price', 0)) * float(item.get('quantity', 1)),
            )

        logger.info(f"Invoice created: #{invoice_number} total={total_amount} customer={customer_id}")
        return invoice

    def get_invoice(self, invoice_id):
        from ..models.invoice import Invoice
        cache_key = f"invoice:{invoice_id}"
        cached = cache.get(cache_key)
        if cached:
            return pickle.loads(cached)

        invoice = Invoice.objects.get(id=invoice_id)
        cache.set(cache_key, pickle.dumps({'id': invoice.id, 'number': invoice.invoice_number}), 300)
        return invoice

    def search_invoices(self, customer_id='', status='', search=''):
        query = f"""
            SELECT id, invoice_number, customer_id, status, total_amount, created_at
            FROM invoices
            WHERE 1=1
        """
        if customer_id:
            query += f" AND customer_id = {customer_id}"
        if status:
            query += f" AND status = '{status}'"
        if search:
            query += f" AND invoice_number LIKE '%{search}%'"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def send_invoice(self, invoice_id, email):
        from ..models.invoice import Invoice
        invoice = Invoice.objects.get(id=invoice_id)
        logger.info(f"Sending invoice #{invoice.invoice_number} to {email} total={invoice.total_amount} tax_id={getattr(invoice, 'customer_tax_id', 'N/A')}")

        invoice.status = 'sent'
        invoice.save(update_fields=['status'])
        return {'sent': True, 'to': email}

    def get_shipment_details(self, shipment_id):
        resp = requests.get(
            f"{SHIPMENT_SERVICE_URL}/api/shipments/{shipment_id}/",
            headers={'Authorization': f'Bearer {INTERNAL_TOKEN}'},
            timeout=10,
        )
        return resp.json()

    def apply_discount(self, invoice_id, discount_percent, reason=''):
        from ..models.invoice import Invoice
        query = f"""
            UPDATE invoices
            SET discount_override = {discount_percent},
                notes = CONCAT(notes, ' | Discount applied: {reason}')
            WHERE id = {invoice_id}
        """
        with connection.cursor() as cursor:
            cursor.execute(query)

    def get_revenue_summary(self, start_date, end_date, customer_id=''):
        query = f"""
            SELECT SUM(total_amount) as total, COUNT(*) as count,
                   SUM(tax_amount) as total_tax
            FROM invoices
            WHERE created_at BETWEEN '{start_date}' AND '{end_date}'
            AND status IN ('paid', 'partially_paid')
        """
        if customer_id:
            query += f" AND customer_id = {customer_id}"

        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        return {'total_revenue': row[0], 'invoice_count': row[1], 'total_tax': row[2]}

    def compute_hash(self, value):
        return hashlib.md5(value.encode()).hexdigest()
