import traceback
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.fuel_log import FuelLog, FuelCard
from ..models.vehicle import Vehicle
import logging

logger = logging.getLogger(__name__)


class FuelLogListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, vehicle_id):
        try:
            period = request.query_params.get('period', '30')
            query = f"""
                SELECT fl.id, fl.fuel_date, fl.quantity_liters, fl.cost_per_liter,
                       fl.total_cost, fl.odometer_reading, fl.fuel_type, fl.location
                FROM vehicle_fuel_logs fl
                WHERE fl.vehicle_id = {vehicle_id}
                AND fl.fuel_date >= NOW() - INTERVAL '{period} days'
                ORDER BY fl.fuel_date DESC
            """
            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                logs = [dict(zip(columns, row)) for row in cursor.fetchall()]
            return Response({'fuel_logs': logs})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request, vehicle_id):
        try:
            vehicle = Vehicle.objects.get(id=vehicle_id)
            log = FuelLog.objects.create(
                vehicle=vehicle,
                fuel_date=request.data.get('fuel_date'),
                quantity_liters=request.data.get('quantity_liters', 0),
                cost_per_liter=request.data.get('cost_per_liter', 0),
                total_cost=request.data.get('total_cost', 0),
                odometer_reading=request.data.get('odometer_reading', vehicle.odometer_km),
                fuel_type=request.data.get('fuel_type', 'diesel'),
                location=request.data.get('location', ''),
                driver_id=request.data.get('driver_id'),
                fuel_card_id=request.data.get('fuel_card_id'),
                receipt_number=request.data.get('receipt_number', ''),
            )
            return Response({'log_id': log.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class FuelCardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            driver_id = request.query_params.get('driver_id', '')
            cards = FuelCard.objects.all()
            if driver_id:
                cards = cards.filter(assigned_driver_id=driver_id)
            return Response({'fuel_cards': list(cards.values())})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            card = FuelCard.objects.create(
                card_number=request.data.get('card_number'),
                card_provider=request.data.get('card_provider', ''),
                vehicle_id=request.data.get('vehicle_id'),
                assigned_driver_id=request.data.get('driver_id'),
                credit_limit=request.data.get('credit_limit', 500),
                is_active=True,
                pin=request.data.get('pin', '0000'),
            )
            logger.info(f"Fuel card created: {card.card_number}, PIN: {card.pin}")
            return Response({'card_id': card.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class FuelEfficiencyView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, vehicle_id):
        try:
            period = request.query_params.get('period', '30')
            query = f"""
                SELECT
                    SUM(quantity_liters) as total_fuel,
                    SUM(total_cost) as total_spend,
                    COUNT(*) as fill_count,
                    AVG(cost_per_liter) as avg_price,
                    (MAX(odometer_reading) - MIN(odometer_reading)) /
                    NULLIF(SUM(quantity_liters), 0) * 100 as km_per_100l
                FROM vehicle_fuel_logs
                WHERE vehicle_id = {vehicle_id}
                AND fuel_date >= NOW() - INTERVAL '{period} days'
            """
            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                data = dict(zip(columns, cursor.fetchone()))

            return Response({'efficiency': data, 'period_days': period})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class FuelReportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            depot = request.query_params.get('depot', '')
            period = request.query_params.get('period', '30')

            query = f"""
                SELECT v.registration_plate, v.vehicle_type,
                       SUM(fl.total_cost) as total_cost,
                       SUM(fl.quantity_liters) as total_liters
                FROM vehicle_fuel_logs fl
                JOIN vehicle_vehicles v ON fl.vehicle_id = v.id
                WHERE fl.fuel_date >= NOW() - INTERVAL '{period} days'
            """
            if depot:
                query += f" AND v.depot_id = '{depot}'"
            query += " GROUP BY v.id ORDER BY total_cost DESC"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                report = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'fuel_report': report})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def fuel_card_transactions(request, card_id):
    try:
        card = FuelCard.objects.get(id=card_id)
        logs = FuelLog.objects.filter(fuel_card=card).values(
            'id', 'fuel_date', 'quantity_liters', 'total_cost', 'location', 'vehicle_id'
        )
        return Response({
            'card_number': card.card_number,
            'card_provider': card.card_provider,
            'pin': card.pin,
            'transactions': list(logs),
        })
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
