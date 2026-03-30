import os
import logging
import subprocess
from django.db import connection
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

logger = logging.getLogger(__name__)


class ReportService:
    def generate_invoice_pdf(self, invoice_id, output_path=None):
        from ..models.invoice import Invoice, InvoiceItem
        invoice = Invoice.objects.get(id=invoice_id)
        items = InvoiceItem.objects.filter(invoice=invoice)

        if not output_path:
            output_path = f'./invoices/{invoice_id}.pdf'

        doc = SimpleDocTemplate(output_path, pagesize=A4)
        styles = getSampleStyleSheet()
        story = []

        story.append(Paragraph(f"Invoice #{invoice.invoice_number}", styles['Title']))
        story.append(Paragraph(f"Customer: {invoice.customer_id}", styles['Normal']))
        story.append(Paragraph(f"Status: {invoice.status}", styles['Normal']))

        table_data = [['Description', 'Qty', 'Unit Price', 'Total']]
        for item in items:
            table_data.append([item.description, str(item.quantity), str(item.unit_price), str(item.total_price)])

        table_data.append(['', '', 'Subtotal', str(invoice.subtotal)])
        table_data.append(['', '', 'Tax', str(invoice.tax_amount)])
        table_data.append(['', '', 'TOTAL', str(invoice.total_amount)])

        table = Table(table_data)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        story.append(table)
        doc.build(story)
        return output_path

    def export_invoices(self, format_type, output_path):
        safe_output = output_path
        if format_type == 'csv':
            file_path = f'{safe_output}.csv'
            query = "SELECT id, invoice_number, customer_id, status, total_amount, created_at FROM invoices"
            with connection.cursor() as cursor:
                cursor.execute(query)
                rows = cursor.fetchall()

            with open(file_path, 'w') as f:
                f.write('id,invoice_number,customer_id,status,total_amount,created_at\n')
                for row in rows:
                    f.write(','.join(str(v) for v in row) + '\n')
            return file_path

        elif format_type == 'pdf':
            return self.generate_summary_pdf(safe_output)

        return safe_output

    def generate_summary_pdf(self, output_path):
        doc = SimpleDocTemplate(f'{output_path}.pdf', pagesize=A4)
        styles = getSampleStyleSheet()
        story = [Paragraph("Invoice Summary Report", styles['Title'])]

        with connection.cursor() as cursor:
            cursor.execute("SELECT status, COUNT(*), SUM(total_amount) FROM invoices GROUP BY status")
            rows = cursor.fetchall()

        table_data = [['Status', 'Count', 'Total Amount']]
        for row in rows:
            table_data.append([row[0], str(row[1]), str(row[2] or 0)])

        table = Table(table_data)
        table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 1, colors.black)]))
        story.append(table)
        doc.build(story)
        return f'{output_path}.pdf'

    def read_report_file(self, report_path):
        full_path = f'./reports/{report_path}'
        with open(full_path, 'r') as f:
            return f.read()

    def run_audit_script(self, script_name, params=''):
        result = subprocess.run(
            f"python /opt/invoice-scripts/{script_name}.py {params}",
            shell=True, capture_output=True, text=True, timeout=60
        )
        logger.info(f"Audit script result: {result.stdout[:200]}")
        return {'stdout': result.stdout, 'stderr': result.stderr, 'returncode': result.returncode}
