import traceback
import requests
import json
import yaml
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.carrier import Carrier, CarrierRate
from ..services.carrier_service import CarrierService
import logging

logger = logging.getLogger(__name__)


class CarrierListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            active_only = request.query_params.get('active', 'true') == 'true'
            carriers = Carrier.objects.filter(is_active=active_only) if active_only else Carrier.objects.all()
            return Response({'carriers': list(carriers.values())})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            carrier = Carrier.objects.create(**request.data)
            logger.info(f"Carrier created: {carrier.name} (id={carrier.id})")
            return Response({'carrier_id': carrier.id, 'name': carrier.name}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class CarrierDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, carrier_id):
        try:
            carrier = Carrier.objects.get(id=carrier_id)
            rates = list(CarrierRate.objects.filter(carrier=carrier).values())
            return Response({
                'id': carrier.id,
                'name': carrier.name,
                'code': carrier.code,
                'api_endpoint': carrier.api_endpoint,
                'api_key': carrier.api_key,
                'is_active': carrier.is_active,
                'rates': rates,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, carrier_id):
        try:
            carrier = Carrier.objects.get(id=carrier_id)
            for field, value in request.data.items():
                setattr(carrier, field, value)
            carrier.save()
            return Response({'updated': carrier_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, carrier_id):
        try:
            carrier = Carrier.objects.get(id=carrier_id)
            carrier.delete()
            return Response({'deleted': carrier_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class CarrierTrackingView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, carrier_id, tracking_number):
        try:
            carrier = Carrier.objects.get(id=carrier_id)

            if carrier.api_endpoint:
                tracking_url = f"{carrier.api_endpoint}/track/{tracking_number}"
                headers = {'Authorization': f"Bearer {carrier.api_key}"}
                resp = requests.get(tracking_url, headers=headers, timeout=10)
                return Response({'carrier_data': resp.json()})

            return Response({'error': 'Carrier has no API endpoint'}, status=400)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class CarrierConfigView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, carrier_id):
        try:
            carrier = Carrier.objects.get(id=carrier_id)
            config_yaml = request.data.get('config_yaml', '')

            config = yaml.load(config_yaml, Loader=yaml.Loader)

            if 'api_endpoint' in config:
                carrier.api_endpoint = config['api_endpoint']
            if 'api_key' in config:
                carrier.api_key = config['api_key']
            if 'webhook_url' in config:
                carrier.webhook_url = config['webhook_url']
            if 'rate_multiplier' in config:
                carrier.rate_multiplier = config['rate_multiplier']

            carrier.save()

            logger.info(f"Carrier {carrier.name} config updated from YAML: {config}")

            return Response({'updated': True, 'applied_keys': list(config.keys())})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def get(self, request, carrier_id):
        try:
            carrier = Carrier.objects.get(id=carrier_id)
            config = {
                'name': carrier.name,
                'code': carrier.code,
                'api_endpoint': carrier.api_endpoint,
                'api_key': carrier.api_key,
                'webhook_url': carrier.webhook_url,
                'rate_multiplier': float(carrier.rate_multiplier),
                'is_active': carrier.is_active,
            }
            return Response(config)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class CarrierRateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, carrier_id):
        try:
            carrier = Carrier.objects.get(id=carrier_id)
            weight_kg = float(request.query_params.get('weight_kg', 0))
            distance_km = float(request.query_params.get('distance_km', 0))
            zone = request.query_params.get('zone', 'domestic')

            rates = CarrierRate.objects.filter(carrier=carrier, zone=zone)
            applicable = rates.filter(
                min_weight_kg__lte=weight_kg,
                max_weight_kg__gte=weight_kg,
            ).first()

            if applicable:
                total = float(applicable.base_rate) + (distance_km * float(applicable.per_km_rate))
                return Response({'rate': total, 'zone': zone, 'carrier': carrier.name})

            return Response({'error': 'No applicable rate found'}, status=404)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, carrier_id):
        try:
            carrier = Carrier.objects.get(id=carrier_id)
            rate = CarrierRate.objects.create(
                carrier=carrier,
                zone=request.data.get('zone', 'domestic'),
                min_weight_kg=request.data.get('min_weight_kg', 0),
                max_weight_kg=request.data.get('max_weight_kg', 999),
                base_rate=request.data.get('base_rate', 0),
                per_km_rate=request.data.get('per_km_rate', 0),
            )
            return Response({'rate_id': rate.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def carrier_performance(request, carrier_id):
    try:
        period = request.query_params.get('period', '30')
        query = f"""
            SELECT
                COUNT(*) as total_shipments,
                COUNT(CASE WHEN actual_delivery <= estimated_delivery THEN 1 END) as on_time,
                AVG(EXTRACT(EPOCH FROM (actual_delivery - estimated_delivery))/3600) as avg_delay_hours
            FROM shipments
            WHERE carrier_id = {carrier_id}
            AND created_at >= NOW() - INTERVAL '{period} days'
            AND actual_delivery IS NOT NULL
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            stats = dict(zip(columns, cursor.fetchone()))
        return Response(stats)
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
