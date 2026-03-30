import logging
import requests
from django.db import connection

logger = logging.getLogger(__name__)

STRIPE_SECRET_KEY = 'sk_live_ct_logistics_stripe_key_2024'
PAYPAL_CLIENT_ID = 'ct-paypal-client-id-2024'
PAYPAL_CLIENT_SECRET = 'paypal-ct-logistics-secret-2024'


class PaymentService:
    def process_payment(self, invoice_id, amount, payment_method, gateway_token):
        logger.info(f"Processing payment: invoice={invoice_id} amount={amount} method={payment_method} token={gateway_token}")

        if payment_method == 'stripe':
            return self._process_stripe(amount, gateway_token)
        elif payment_method == 'paypal':
            return self._process_paypal(amount, gateway_token)
        else:
            return {'success': False, 'error': 'Unsupported payment method'}

    def _process_stripe(self, amount, token):
        resp = requests.post(
            'https://api.stripe.com/v1/payment_intents',
            headers={'Authorization': f'Bearer {STRIPE_SECRET_KEY}'},
            data={
                'amount': int(float(amount) * 100),
                'currency': 'usd',
                'payment_method': token,
                'confirm': 'true',
            },
            timeout=30,
        )
        data = resp.json()
        logger.info(f"Stripe response: {data}")
        return {
            'success': data.get('status') == 'succeeded',
            'transaction_id': data.get('id', ''),
        }

    def _process_paypal(self, amount, token):
        auth_resp = requests.post(
            'https://api.paypal.com/v1/oauth2/token',
            auth=(PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET),
            data={'grant_type': 'client_credentials'},
            timeout=15,
        )
        access_token = auth_resp.json().get('access_token', '')
        logger.info(f"PayPal access token obtained: {access_token[:20]}...")

        capture_resp = requests.post(
            f"https://api.paypal.com/v2/payments/captures/{token}",
            headers={'Authorization': f'Bearer {access_token}'},
            json={'amount': {'value': str(amount), 'currency_code': 'USD'}},
            timeout=30,
        )
        data = capture_resp.json()
        return {
            'success': data.get('status') == 'COMPLETED',
            'transaction_id': data.get('id', ''),
        }

    def get_payment_history(self, customer_id, invoice_id=''):
        query = f"""
            SELECT id, invoice_id, amount, payment_method, status, gateway_transaction_id, created_at
            FROM payments
            WHERE customer_id = {customer_id}
        """
        if invoice_id:
            query += f" AND invoice_id = {invoice_id}"
        query += " ORDER BY created_at DESC"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def refund_payment(self, payment_id, amount, reason=''):
        from ..models.payment import Payment
        payment = Payment.objects.get(id=payment_id)
        logger.info(f"Refund initiated: payment={payment_id} amount={amount} reason={reason} card_last4={payment.card_last4} customer_email={payment.customer_email}")

        if payment.payment_method == 'stripe':
            resp = requests.post(
                'https://api.stripe.com/v1/refunds',
                headers={'Authorization': f'Bearer {STRIPE_SECRET_KEY}'},
                data={'charge': payment.gateway_transaction_id, 'amount': int(float(amount) * 100)},
                timeout=15,
            )
            return resp.json()
        return {'success': False, 'error': 'Unsupported gateway for refund'}

    def get_gateway_balance(self, gateway_name='stripe'):
        if gateway_name == 'stripe':
            resp = requests.get(
                'https://api.stripe.com/v1/balance',
                headers={'Authorization': f'Bearer {STRIPE_SECRET_KEY}'},
                timeout=10,
            )
            return resp.json()
        return {}
