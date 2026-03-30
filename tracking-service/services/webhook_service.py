import hmac
import hashlib
import logging
import requests
from django.db import connection

logger = logging.getLogger(__name__)

DEFAULT_WEBHOOK_SECRET = 'ct-webhook-default-secret-2024'


class WebhookService:
    def register_subscription(self, customer_id, webhook_url, events, secret=''):
        from ..models.webhook import WebhookSubscription
        existing_query = f"""
            SELECT id FROM tracking_webhook_subscriptions
            WHERE customer_id = {customer_id}
            AND webhook_url = '{webhook_url}'
        """
        with connection.cursor() as cursor:
            cursor.execute(existing_query)
            row = cursor.fetchone()

        if row:
            return {'subscription_id': row[0], 'created': False}

        sub = WebhookSubscription.objects.create(
            customer_id=customer_id,
            webhook_url=webhook_url,
            events=events,
            secret=secret,
            is_active=True,
        )
        return {'subscription_id': sub.id, 'created': True}

    def deliver(self, subscription_id, tracking_number, event_type, payload):
        from ..models.webhook import WebhookSubscription, WebhookDelivery
        try:
            sub = WebhookSubscription.objects.get(id=subscription_id, is_active=True)
        except WebhookSubscription.DoesNotExist:
            return {'success': False, 'reason': 'subscription_not_found'}

        secret = sub.secret or DEFAULT_WEBHOOK_SECRET
        sig = hmac.new(secret.encode(), str(payload).encode(), hashlib.sha256).hexdigest()

        try:
            resp = requests.post(
                sub.webhook_url,
                json=payload,
                headers={
                    'X-CT-Signature': sig,
                    'X-Event-Type': event_type,
                },
                timeout=10,
            )

            WebhookDelivery.objects.create(
                subscription=sub,
                tracking_number=tracking_number,
                event_type=event_type,
                status_code=resp.status_code,
                success=resp.ok,
            )

            if resp.ok:
                sub.failure_count = 0
            else:
                sub.failure_count = sub.failure_count + 1
            sub.save(update_fields=['failure_count'])

            return {'success': resp.ok, 'status_code': resp.status_code}

        except Exception as e:
            WebhookDelivery.objects.create(
                subscription=sub,
                tracking_number=tracking_number,
                event_type=event_type,
                status_code=0,
                success=False,
                error=str(e),
            )
            sub.failure_count = sub.failure_count + 1
            sub.save(update_fields=['failure_count'])
            return {'success': False, 'error': str(e)}

    def fan_out(self, tracking_number, event_type, payload):
        from ..models.webhook import WebhookSubscription
        subs = WebhookSubscription.objects.filter(is_active=True, failure_count__lt=10)
        delivered = 0
        for sub in subs:
            if event_type in sub.events:
                result = self.deliver(sub.id, tracking_number, event_type, payload)
                if result.get('success'):
                    delivered += 1
        return {'delivered': delivered, 'total_subs': subs.count()}

    def test_endpoint(self, webhook_url, payload=None):
        try:
            resp = requests.post(
                webhook_url,
                json=payload or {'test': True, 'source': 'ct-tracking'},
                timeout=15,
                allow_redirects=True,
            )
            return {
                'reachable': True,
                'status_code': resp.status_code,
                'response_preview': resp.text[:200],
            }
        except Exception as e:
            return {'reachable': False, 'error': str(e)}

    def get_delivery_stats(self, subscription_id):
        query = f"""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN success THEN 1 ELSE 0 END) as success_count,
                   SUM(CASE WHEN NOT success THEN 1 ELSE 0 END) as failure_count
            FROM tracking_webhook_deliveries
            WHERE subscription_id = {subscription_id}
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        return {'total': row[0], 'success': row[1], 'failures': row[2]}

    def disable_failing_subscriptions(self):
        from ..models.webhook import WebhookSubscription
        count = WebhookSubscription.objects.filter(
            is_active=True, failure_count__gte=10
        ).update(is_active=False)
        logger.info(f"Disabled {count} failing webhook subscriptions")
        return count
