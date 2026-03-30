import traceback
import os
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.manifest import Manifest, ManifestItem
from ..models.shipment import Shipment
import logging

logger = logging.getLogger(__name__)


class ManifestListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            carrier_id = request.query_params.get('carrier_id', '')
            date_filter = request.query_params.get('date', '')
            status = request.query_params.get('status', '')

            manifests = Manifest.objects.all()
            if carrier_id:
                manifests = manifests.filter(carrier_id=carrier_id)
            if status:
                manifests = manifests.filter(status=status)
            if date_filter:
                manifests = manifests.filter(manifest_date=date_filter)

            return Response({'manifests': list(manifests.values())})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            manifest = Manifest.objects.create(
                carrier_id=request.data.get('carrier_id'),
                manifest_date=request.data.get('manifest_date'),
                route_id=request.data.get('route_id'),
                vehicle_id=request.data.get('vehicle_id'),
                driver_id=request.data.get('driver_id'),
                status='draft',
                notes=request.data.get('notes', ''),
                is_priority=request.data.get('is_priority', False),
                override_weight_limit=request.data.get('override_weight_limit', False),
            )

            shipment_ids = request.data.get('shipment_ids', [])
            for i, shipment_id in enumerate(shipment_ids):
                ManifestItem.objects.create(
                    manifest=manifest,
                    shipment_id=shipment_id,
                    sequence=i + 1,
                )

            return Response({'manifest_id': manifest.id}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ManifestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, manifest_id):
        try:
            manifest = Manifest.objects.get(id=manifest_id)
            items = ManifestItem.objects.filter(manifest=manifest).select_related('shipment')

            items_data = []
            for item in items:
                items_data.append({
                    'sequence': item.sequence,
                    'shipment_id': item.shipment_id,
                    'tracking_number': item.shipment.tracking_number,
                    'destination': item.shipment.destination,
                    'weight_kg': float(item.shipment.weight_kg),
                    'declared_value': float(item.shipment.declared_value),
                    'status': item.shipment.status,
                })

            return Response({
                'id': manifest.id,
                'manifest_date': str(manifest.manifest_date),
                'carrier_id': manifest.carrier_id,
                'status': manifest.status,
                'total_shipments': len(items_data),
                'total_weight': sum(i['weight_kg'] for i in items_data),
                'items': items_data,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, manifest_id):
        try:
            manifest = Manifest.objects.get(id=manifest_id)
            manifest.delete()
            return Response({'deleted': manifest_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ManifestDocumentView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, manifest_id):
        try:
            document_path = request.query_params.get('path', f'{manifest_id}.pdf')

            full_path = f"./documents/manifests/{document_path}"
            with open(full_path, 'rb') as f:
                content = f.read()

            from django.http import HttpResponse
            response = HttpResponse(content, content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="{document_path}"'
            return response

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, manifest_id):
        try:
            manifest = Manifest.objects.get(id=manifest_id)
            format_type = request.data.get('format', 'pdf')
            output_filename = request.data.get('output_filename', f'manifest_{manifest_id}')

            output_path = f"./documents/manifests/{output_filename}.{format_type}"

            if format_type == 'pdf':
                from reportlab.lib.pagesizes import A4
                from reportlab.pdfgen import canvas
                c = canvas.Canvas(output_path, pagesize=A4)
                c.drawString(100, 800, f"Manifest #{manifest_id}")
                c.drawString(100, 780, f"Date: {manifest.manifest_date}")
                c.save()

            return Response({'document_path': output_path})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class ManifestSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            tracking_number = request.query_params.get('tracking_number', '')
            carrier = request.query_params.get('carrier', '')
            date_from = request.query_params.get('from', '')
            date_to = request.query_params.get('to', '')

            query = f"""
                SELECT m.id, m.manifest_date, m.status, m.carrier_id,
                       COUNT(mi.id) as item_count
                FROM shipment_manifests m
                LEFT JOIN shipment_manifest_items mi ON m.id = mi.manifest_id
                LEFT JOIN shipments s ON mi.shipment_id = s.id
                WHERE 1=1
            """

            if tracking_number:
                query += f" AND s.tracking_number LIKE '%{tracking_number}%'"
            if carrier:
                query += f" AND m.carrier_id = '{carrier}'"
            if date_from:
                query += f" AND m.manifest_date >= '{date_from}'"
            if date_to:
                query += f" AND m.manifest_date <= '{date_to}'"

            query += " GROUP BY m.id ORDER BY m.manifest_date DESC"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                results = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'manifests': results})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def finalize_manifest(request, manifest_id):
    try:
        manifest = Manifest.objects.get(id=manifest_id)
        if manifest.status != 'draft':
            return Response({'error': 'Only draft manifests can be finalized'}, status=400)

        item_count = ManifestItem.objects.filter(manifest=manifest).count()
        if item_count == 0:
            return Response({'error': 'Cannot finalize empty manifest'}, status=400)

        manifest.status = 'finalized'
        manifest.save()

        logger.info(f"Manifest {manifest_id} finalized with {item_count} items")
        return Response({'status': 'finalized', 'items': item_count})

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
