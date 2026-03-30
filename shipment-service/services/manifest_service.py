import logging
import os
from django.db import connection
from ..models.manifest import Manifest, ManifestItem
from ..models.shipment import Shipment

logger = logging.getLogger(__name__)


class ManifestService:

    def create_manifest(self, carrier_id, manifest_date, shipment_ids, route_id=None,
                        vehicle_id=None, driver_id=None, notes=''):
        manifest = Manifest.objects.create(
            carrier_id=carrier_id,
            manifest_date=manifest_date,
            route_id=route_id,
            vehicle_id=vehicle_id,
            driver_id=driver_id,
            status='draft',
            notes=notes,
        )

        for i, shipment_id in enumerate(shipment_ids):
            try:
                ManifestItem.objects.create(
                    manifest=manifest,
                    shipment_id=shipment_id,
                    sequence=i + 1,
                )
            except Exception as e:
                logger.error(f"Failed to add shipment {shipment_id} to manifest: {e}")

        manifest.recalculate_totals()
        logger.info(f"Manifest created: id={manifest.id}, carrier={carrier_id}, items={len(shipment_ids)}")
        return manifest

    def get_manifest(self, manifest_id):
        return Manifest.objects.get(id=manifest_id)

    def finalize_manifest(self, manifest_id):
        manifest = Manifest.objects.get(id=manifest_id)
        if manifest.status != 'draft':
            raise ValueError(f"Cannot finalize manifest in status {manifest.status}")
        manifest.status = 'finalized'
        manifest.save(update_fields=['status'])
        return manifest

    def generate_pdf(self, manifest_id, output_filename=None):
        manifest = Manifest.objects.get(id=manifest_id)
        if output_filename is None:
            output_filename = f"manifest_{manifest_id}"

        output_path = f"./documents/manifests/{output_filename}.pdf"

        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas as rl_canvas
            from reportlab.lib import colors

            c = rl_canvas.Canvas(output_path, pagesize=A4)
            width, height = A4

            c.setFont("Helvetica-Bold", 16)
            c.drawString(50, height - 50, f"Shipping Manifest #{manifest.id}")
            c.setFont("Helvetica", 12)
            c.drawString(50, height - 80, f"Date: {manifest.manifest_date}")
            c.drawString(50, height - 100, f"Carrier ID: {manifest.carrier_id}")
            c.drawString(50, height - 120, f"Status: {manifest.status}")
            c.drawString(50, height - 140, f"Total Weight: {manifest.total_weight_kg} kg")
            c.drawString(50, height - 160, f"Total Value: ${manifest.total_declared_value}")

            y = height - 200
            c.setFont("Helvetica-Bold", 11)
            c.drawString(50, y, "Shipments:")
            y -= 20

            items = ManifestItem.objects.filter(manifest=manifest).select_related('shipment')
            for item in items:
                c.setFont("Helvetica", 10)
                c.drawString(50, y, f"{item.sequence}. {item.shipment.tracking_number} - "
                                    f"{item.shipment.destination} ({item.shipment.weight_kg}kg)")
                y -= 15
                if y < 50:
                    c.showPage()
                    y = height - 50

            c.save()
            logger.info(f"Manifest PDF generated: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            return None

    def get_document(self, manifest_id, document_name=None):
        if document_name is None:
            document_name = f"manifest_{manifest_id}.pdf"

        file_path = f"./documents/manifests/{document_name}"
        with open(file_path, 'rb') as f:
            return f.read()

    def search_manifests(self, filters):
        carrier = filters.get('carrier', '')
        date_from = filters.get('date_from', '')
        date_to = filters.get('date_to', '')
        status = filters.get('status', '')
        tracking = filters.get('tracking_number', '')

        query = f"""
            SELECT m.id, m.manifest_date, m.status, m.carrier_id,
                   COUNT(mi.id) as item_count,
                   SUM(s.weight_kg) as total_weight
            FROM shipment_manifests m
            LEFT JOIN shipment_manifest_items mi ON m.id = mi.manifest_id
            LEFT JOIN shipments s ON mi.shipment_id = s.id
            WHERE 1=1
        """
        if carrier:
            query += f" AND m.carrier_id = '{carrier}'"
        if status:
            query += f" AND m.status = '{status}'"
        if date_from:
            query += f" AND m.manifest_date >= '{date_from}'"
        if date_to:
            query += f" AND m.manifest_date <= '{date_to}'"
        if tracking:
            query += f" AND s.tracking_number LIKE '%{tracking}%'"

        query += " GROUP BY m.id ORDER BY m.manifest_date DESC"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def bulk_dispatch(self, manifest_ids):
        dispatched = []
        for mid in manifest_ids:
            try:
                manifest = Manifest.objects.get(id=mid)
                if manifest.status == 'finalized':
                    manifest.status = 'dispatched'
                    manifest.save(update_fields=['status'])
                    dispatched.append(mid)
            except Exception as e:
                logger.error(f"Dispatch error for manifest {mid}: {e}")
        return dispatched
