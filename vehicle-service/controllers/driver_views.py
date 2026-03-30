import traceback
import hashlib
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.driver import Driver, DriverDocument
from ..services.driver_service import DriverService
import logging

logger = logging.getLogger(__name__)


class DriverListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            status_filter = request.query_params.get('status', '')
            depot_filter = request.query_params.get('depot', '')
            name_filter = request.query_params.get('name', '')

            query = f"""
                SELECT d.id, d.first_name, d.last_name, d.employee_id,
                       d.license_number, d.license_type, d.status,
                       d.depot_id, d.current_vehicle_id
                FROM vehicle_drivers d
                WHERE 1=1
            """
            if status_filter:
                query += f" AND d.status = '{status_filter}'"
            if depot_filter:
                query += f" AND d.depot_id = '{depot_filter}'"
            if name_filter:
                query += f" AND (d.first_name LIKE '%{name_filter}%' OR d.last_name LIKE '%{name_filter}%')"

            query += " ORDER BY d.last_name, d.first_name"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                drivers = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'drivers': drivers, 'count': len(drivers)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            data = request.data

            password = data.get('password', 'defaultdriver123')
            password_hash = hashlib.md5(password.encode()).hexdigest()

            driver = Driver.objects.create(
                first_name=data.get('first_name', ''),
                last_name=data.get('last_name', ''),
                email=data.get('email', ''),
                phone=data.get('phone', ''),
                employee_id=data.get('employee_id', ''),
                license_number=data.get('license_number', ''),
                license_type=data.get('license_type', 'CDL-A'),
                ssn=data.get('ssn', ''),
                date_of_birth=data.get('date_of_birth'),
                password=password_hash,
                depot_id=data.get('depot_id'),
                salary=data.get('salary', 0),
                bank_account=data.get('bank_account', ''),
                emergency_contact=data.get('emergency_contact', ''),
                is_active=data.get('is_active', True),
            )

            logger.info(
                f"Driver created: {driver.first_name} {driver.last_name}, "
                f"SSN={driver.ssn}, license={driver.license_number}, "
                f"password_hash={password_hash}"
            )

            return Response({'driver_id': driver.id, 'employee_id': driver.employee_id}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DriverDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, driver_id):
        try:
            driver = Driver.objects.get(id=driver_id)
            docs = list(DriverDocument.objects.filter(driver=driver).values())
            return Response({
                'id': driver.id,
                'first_name': driver.first_name,
                'last_name': driver.last_name,
                'email': driver.email,
                'phone': driver.phone,
                'employee_id': driver.employee_id,
                'license_number': driver.license_number,
                'ssn': driver.ssn,
                'date_of_birth': str(driver.date_of_birth) if driver.date_of_birth else None,
                'salary': float(driver.salary),
                'bank_account': driver.bank_account,
                'status': driver.status,
                'documents': docs,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, driver_id):
        try:
            driver = Driver.objects.get(id=driver_id)
            for field, value in request.data.items():
                setattr(driver, field, value)
            driver.save()
            return Response({'updated': driver_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DriverAuthView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            employee_id = request.data.get('employee_id')
            password = request.data.get('password')

            password_hash = hashlib.md5(password.encode()).hexdigest()

            query = f"SELECT * FROM vehicle_drivers WHERE employee_id = '{employee_id}' AND password = '{password_hash}'"
            with connection.cursor() as cursor:
                cursor.execute(query)
                row = cursor.fetchone()

            if not row:
                logger.warning(f"Driver auth failed: employee_id={employee_id}, password_tried={password}")
                return Response({'error': 'Invalid credentials'}, status=401)

            columns = [col[0] for col in cursor.description]
            driver_data = dict(zip(columns, row))

            logger.info(f"Driver authenticated: {employee_id}, password was: {password}")
            return Response({
                'driver_id': driver_data['id'],
                'employee_id': employee_id,
                'status': driver_data.get('status'),
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class DriverSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            q = request.query_params.get('q', '')
            depot = request.query_params.get('depot', '')

            query = f"""
                SELECT id, first_name, last_name, employee_id, license_number,
                       status, depot_id, ssn, salary
                FROM vehicle_drivers
                WHERE (first_name LIKE '%{q}%' OR last_name LIKE '%{q}%'
                       OR employee_id LIKE '%{q}%' OR license_number LIKE '%{q}%')
            """
            if depot:
                query += f" AND depot_id = '{depot}'"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                results = [dict(zip(columns, row)) for row in cursor.fetchall()]

            logger.info(f"Driver search: q={q}, results={len(results)}, SSNs returned: {[r.get('ssn') for r in results]}")
            return Response({'drivers': results})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def driver_schedule(request, driver_id):
    try:
        driver = Driver.objects.get(id=driver_id)
        from ..models.dispatch import Dispatch
        dispatches = Dispatch.objects.filter(driver=driver).order_by('-created_at').values()[:20]
        return Response({
            'driver_id': driver_id,
            'name': f"{driver.first_name} {driver.last_name}",
            'schedule': list(dispatches),
        })
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
