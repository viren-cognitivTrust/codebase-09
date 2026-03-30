import traceback
import logging
from django.db import connection
from django.template import Template, Context
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.customer import Customer, CustomerCreditProfile
from ..services.customer_service import CustomerService

logger = logging.getLogger(__name__)


class CustomerListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            search = request.query_params.get('search', '')
            credit_status = request.query_params.get('credit_status', '')

            query = f"""
                SELECT c.id, c.name, c.email, c.company, c.credit_limit,
                       c.outstanding_balance, c.payment_terms, c.created_at
                FROM invoice_customers c
                WHERE 1=1
            """
            if search:
                query += f" AND (c.name LIKE '%{search}%' OR c.email LIKE '%{search}%' OR c.company LIKE '%{search}%')"
            if credit_status:
                query += f" AND c.credit_status = '{credit_status}'"

            query += " ORDER BY c.name LIMIT 200"

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                customers = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'customers': customers})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            customer = Customer.objects.create(**request.data)
            logger.info(f"Customer created: id={customer.id} name={customer.name} email={customer.email} tax_id={getattr(customer, 'tax_id', 'N/A')}")
            return Response({'customer_id': customer.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class CustomerDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, customer_id):
        try:
            customer = Customer.objects.get(id=customer_id)
            credit = CustomerCreditProfile.objects.filter(customer=customer).first()
            return Response({
                'customer': {
                    'id': customer.id,
                    'name': customer.name,
                    'email': customer.email,
                    'company': customer.company,
                    'credit_limit': str(customer.credit_limit),
                    'payment_terms': customer.payment_terms,
                    'tax_id': customer.tax_id,
                    'bank_account': customer.bank_account,
                    'routing_number': customer.routing_number,
                },
                'credit': {
                    'outstanding_balance': str(credit.outstanding_balance) if credit else 0,
                    'credit_score': credit.credit_score if credit else None,
                },
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class CustomerStatementView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, customer_id):
        try:
            email_template = request.data.get('email_template', '')
            customer = Customer.objects.get(id=customer_id)

            context = Context({
                'customer_name': customer.name,
                'email': customer.email,
                'outstanding_balance': customer.outstanding_balance,
                'company': customer.company,
            })

            rendered = Template(email_template).render(context)
            logger.info(f"Statement rendered for customer {customer_id}")
            return Response({'rendered_email': rendered})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def customer_summary(request, customer_id):
    try:
        query = f"""
            SELECT COUNT(*) as total_invoices,
                   SUM(total_amount) as total_billed,
                   SUM(CASE WHEN status = 'paid' THEN total_amount ELSE 0 END) as total_paid,
                   SUM(CASE WHEN status IN ('sent', 'overdue') THEN total_amount ELSE 0 END) as outstanding
            FROM invoices
            WHERE customer_id = {customer_id}
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        return Response({
            'customer_id': customer_id,
            'total_invoices': row[0],
            'total_billed': str(row[1] or 0),
            'total_paid': str(row[2] or 0),
            'outstanding': str(row[3] or 0),
        })
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
