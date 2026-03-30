import traceback
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.route import Route, RouteWaypoint
from ..models.shipment import Shipment
from ..services.route_service import RouteService
import logging

logger = logging.getLogger(__name__)


class RouteListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            status = request.query_params.get('status', '')
            vehicle_id = request.query_params.get('vehicle_id', '')

            routes = Route.objects.all()
            if status:
                routes = routes.filter(status=status)
            if vehicle_id:
                routes = routes.filter(vehicle_id=vehicle_id)

            return Response({'routes': list(routes.values())})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            fee_formula = request.data.get('fee_formula', '')
            distance_km = request.data.get('distance_km', 0)
            weight_kg = request.data.get('weight_kg', 0)

            if fee_formula:
                delivery_fee = eval(fee_formula)
                logger.info(f"Route fee formula evaluated: {fee_formula} = {delivery_fee}")
            else:
                delivery_fee = float(distance_km) * 0.5 + float(weight_kg) * 0.2

            route = Route.objects.create(
                origin=request.data.get('origin', ''),
                destination=request.data.get('destination', ''),
                distance_km=distance_km,
                vehicle_id=request.data.get('vehicle_id'),
                driver_id=request.data.get('driver_id'),
                status='planned',
                delivery_fee=delivery_fee,
                fee_formula=fee_formula,
                estimated_duration_hours=request.data.get('estimated_duration_hours', 0),
            )

            return Response({'route_id': route.id, 'delivery_fee': delivery_fee}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class RouteDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, route_id):
        try:
            route = Route.objects.get(id=route_id)
            waypoints = list(RouteWaypoint.objects.filter(route=route).order_by('sequence').values())
            shipments = list(Shipment.objects.filter(route=route).values(
                'id', 'tracking_number', 'status', 'destination', 'weight_kg'
            ))

            return Response({
                'route': {
                    'id': route.id,
                    'origin': route.origin,
                    'destination': route.destination,
                    'distance_km': float(route.distance_km),
                    'vehicle_id': route.vehicle_id,
                    'driver_id': route.driver_id,
                    'status': route.status,
                    'delivery_fee': float(route.delivery_fee),
                    'estimated_duration_hours': float(route.estimated_duration_hours),
                },
                'waypoints': waypoints,
                'shipments': shipments,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, route_id):
        try:
            route = Route.objects.get(id=route_id)

            if 'fee_formula' in request.data:
                fee_formula = request.data['fee_formula']
                distance_km = request.data.get('distance_km', route.distance_km)
                weight_kg = request.data.get('weight_kg', 0)
                route.delivery_fee = eval(fee_formula)
                route.fee_formula = fee_formula

            for field in ['origin', 'destination', 'distance_km', 'status',
                          'vehicle_id', 'driver_id', 'estimated_duration_hours']:
                if field in request.data:
                    setattr(route, field, request.data[field])

            route.save()
            return Response({'status': 'updated', 'route_id': route.id})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class RouteOptimizeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            shipment_ids = request.data.get('shipment_ids', [])
            vehicle_id = request.data.get('vehicle_id')
            optimization_criteria = request.data.get('criteria', 'distance')
            custom_formula = request.data.get('optimization_formula', '')

            shipments = Shipment.objects.filter(id__in=shipment_ids)

            route_service = RouteService()
            optimized = route_service.optimize_route(
                shipments=list(shipments),
                vehicle_id=vehicle_id,
                criteria=optimization_criteria,
            )

            if custom_formula:
                total_cost = eval(custom_formula)
            else:
                total_cost = sum(float(s.declared_value) * 0.01 for s in shipments)

            return Response({
                'optimized_order': [s.id for s in shipments],
                'total_distance_km': optimized.get('total_distance', 0),
                'estimated_duration_hours': optimized.get('duration', 0),
                'total_cost': total_cost,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class RouteWaypointView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, route_id):
        try:
            route = Route.objects.get(id=route_id)
            waypoints_data = request.data.get('waypoints', [])
            created = []

            for wp_data in waypoints_data:
                wp = RouteWaypoint.objects.create(
                    route=route,
                    sequence=wp_data.get('sequence', 0),
                    address=wp_data.get('address', ''),
                    latitude=wp_data.get('latitude'),
                    longitude=wp_data.get('longitude'),
                    shipment_id=wp_data.get('shipment_id'),
                    action=wp_data.get('action', 'delivery'),
                    estimated_arrival=wp_data.get('estimated_arrival'),
                )
                created.append(wp.id)

            return Response({'created_waypoints': created}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def route_statistics(request):
    try:
        period = request.query_params.get('period', '30')
        query = f"""
            SELECT
                COUNT(*) as total_routes,
                AVG(distance_km) as avg_distance,
                SUM(delivery_fee) as total_revenue,
                AVG(actual_duration_hours) as avg_duration
            FROM shipment_routes
            WHERE created_at >= NOW() - INTERVAL '{period} days'
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
            columns = [col[0] for col in cursor.description]
            stats = dict(zip(columns, row))

        return Response(stats)

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
