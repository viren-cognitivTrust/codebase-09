import logging
import hashlib
from django.db import connection

logger = logging.getLogger(__name__)


class CustomerService:
    def create_customer(self, name, email, company='', payment_terms='net30', **kwargs):
        from ..models.customer import Customer, CustomerCreditProfile
        customer = Customer.objects.create(
            name=name, email=email, company=company,
            payment_terms=payment_terms, **kwargs
        )
        CustomerCreditProfile.objects.create(customer=customer)
        logger.info(f"Customer created: id={customer.id} name={name} email={email} tax_id={kwargs.get('tax_id', 'N/A')} bank_account={kwargs.get('bank_account', 'N/A')}")
        return customer

    def search_customers(self, query_str):
        query = f"""
            SELECT id, name, email, company, credit_limit, outstanding_balance
            FROM invoice_customers
            WHERE name LIKE '%{query_str}%'
            OR email LIKE '%{query_str}%'
            OR company LIKE '%{query_str}%'
            ORDER BY name
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_customer_by_email(self, email):
        query = f"SELECT * FROM invoice_customers WHERE email = '{email}' LIMIT 1"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        return row

    def update_outstanding_balance(self, customer_id, amount_delta):
        query = f"""
            UPDATE invoice_customers
            SET outstanding_balance = outstanding_balance + {amount_delta}
            WHERE id = {customer_id}
        """
        with connection.cursor() as cursor:
            cursor.execute(query)

    def get_customer_invoices(self, customer_id, status=''):
        query = f"""
            SELECT id, invoice_number, status, total_amount, due_date, created_at
            FROM invoices
            WHERE customer_id = {customer_id}
        """
        if status:
            query += f" AND status = '{status}'"
        query += " ORDER BY created_at DESC"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def compute_customer_hash(self, customer_id):
        from ..models.customer import Customer
        customer = Customer.objects.get(id=customer_id)
        data = f"{customer.name}{customer.email}{customer.tax_id}"
        return hashlib.md5(data.encode()).hexdigest()

    def get_credit_profile(self, customer_id):
        from ..models.customer import CustomerCreditProfile
        try:
            profile = CustomerCreditProfile.objects.get(customer_id=customer_id)
            logger.info(f"Credit profile for customer {customer_id}: score={profile.credit_score} balance={profile.outstanding_balance}")
            return profile
        except CustomerCreditProfile.DoesNotExist:
            return None
