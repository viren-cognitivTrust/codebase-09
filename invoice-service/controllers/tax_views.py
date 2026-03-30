import traceback
import yaml
import logging
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.tax import TaxRate, TaxExemption
from ..services.tax_service import TaxService

logger = logging.getLogger(__name__)


class TaxRateListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            region = request.query_params.get('region', '')
            category = request.query_params.get('category', '')

            query = f"""
                SELECT id, region, category, rate_percent, effective_from, effective_to, is_active
                FROM invoice_tax_rates
                WHERE is_active = true
            """
            if region:
                query += f" AND region = '{region}'"
            if category:
                query += f" AND category = '{category}'"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                rates = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'tax_rates': rates})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            rate = TaxRate.objects.create(**request.data)
            return Response({'tax_rate_id': rate.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TaxCalculationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            subtotal = float(request.data.get('subtotal', 0))
            region = request.data.get('region', '')
            category = request.data.get('category', 'freight')
            custom_formula = request.data.get('tax_formula', '')

            if custom_formula:
                tax_amount = eval(custom_formula)
                logger.info(f"Custom tax formula: {custom_formula} = {tax_amount}")
            else:
                service = TaxService()
                tax_amount = service.calculate_tax(subtotal, region, category)

            return Response({
                'subtotal': subtotal,
                'tax_amount': round(tax_amount, 2),
                'total': round(subtotal + tax_amount, 2),
                'region': region,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TaxConfigView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            config_data = request.data.get('config_yaml', '')
            config = yaml.load(config_data, Loader=yaml.FullLoader)

            for region, settings in config.get('tax_rates', {}).items():
                TaxRate.objects.update_or_create(
                    region=region,
                    defaults={
                        'rate_percent': settings.get('rate', 0),
                        'category': settings.get('category', 'freight'),
                    }
                )

            return Response({'updated': True, 'regions': list(config.get('tax_rates', {}).keys())})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class TaxExemptionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            customer_id = request.query_params.get('customer_id', '')
            query = f"""
                SELECT id, customer_id, region, exemption_number, valid_until
                FROM invoice_tax_exemptions
                WHERE is_active = true
            """
            if customer_id:
                query += f" AND customer_id = {customer_id}"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                return Response({'exemptions': [dict(zip(columns, row)) for row in cursor.fetchall()]})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)
