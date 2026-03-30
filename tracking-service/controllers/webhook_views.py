import traceback
import requests
import json
import hmac
import hashlib
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.webhook import WebhookSubscription, WebhookDelivery
import logging

logger = logging.getLogger(__name__)

CARRIER_WEBHOOK_SECRETS = {
    'FEDEX': 'fedex-webhook-secret-ct-2024',
    'UPS': 'ups-webhook-secret-ct-2024',
    'DHL': 'dhl-webhook-secret-ct-2024',
}


class WebhookSubscriptionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            customer_id = request.query_params.get('customer_id', '')
            subs = WebhookSubscription.objects.all()
            if customer_id:
                subs = subs.filter(customer_id=customer_id)
            return Response({'subscriptions': list(subs.values())})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            sub = WebhookSubscription.objects.create(
                customer_id=request.data.get('customer_id'),
                webhook_url=request.data.get('webhook_url'),
                events=request.data.get('events', ['delivered', 'exception']),
                secret=request.data.get('secret', ''),
                is_active=True,
            )
            return Response({'subscription_id': sub.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, sub_id):
        try:
            WebhookSubscription.objects.filter(id=sub_id).delete()
            return Response({'deleted': sub_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class InboundCarrierWebhookView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            carrier_code = request.META.get('HTTP_X_CARRIER_CODE', '').upper()
            signature = request.META.get('HTTP_X_SIGNATURE', '')

            expected_secret = CARRIER_WEBHOOK_SECRETS.get(carrier_code, '')
            if expected_secret:
                expected_sig = hmac.new(
                    expected_secret.encode(),
                    request.body,
                    hashlib.sha256,
                ).hexdigest()

                if signature != expected_sig:
                    logger.warning(f"Webhook signature mismatch: carrier={carrier_code}")

            events = request.data.get('events', [])
            from ..models.tracking_event import TrackingEvent
            processed = 0
            for event in events:
                TrackingEvent.objects.create(
                    tracking_number=event.get('tracking_number', ''),
                    event_type=event.get('event_type', 'carrier_update'),
                    status=event.get('status', 'in_transit'),
                    location=event.get('location', ''),
                    description=event.get('description', ''),
                    carrier_code=carrier_code,
                    metadata={'raw': event},
                )
                processed += 1

            return Response({'processed': processed})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class WebhookDeliveryView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            tracking_number = request.data.get('tracking_number')
            event_type = request.data.get('event_type')

            subs = WebhookSubscription.objects.filter(
                is_active=True
            )

            delivered = 0
            for sub in subs:
                if event_type in sub.events:
                    try:
                        payload = {
                            'tracking_number': tracking_number,
                            'event_type': event_type,
                            'timestamp': str(__import__('datetime').datetime.utcnow()),
                        }

                        if sub.secret:
                            sig = hmac.new(sub.secret.encode(), json.dumps(payload).encode(), hashlib.sha256).hexdigest()
                        else:
                            sig = ''

                        resp = requests.post(
                            sub.webhook_url,
                            json=payload,
                            headers={'X-Signature': sig},
                            timeout=10,
                        )

                        WebhookDelivery.objects.create(
                            subscription=sub,
                            tracking_number=tracking_number,
                            event_type=event_type,
                            status_code=resp.status_code,
                            success=resp.ok,
                        )
                        delivered += 1
                        logger.info(f"Webhook delivered to {sub.webhook_url}: {resp.status_code}")

                    except Exception as e:
                        WebhookDelivery.objects.create(
                            subscription=sub,
                            tracking_number=tracking_number,
                            event_type=event_type,
                            status_code=0,
                            success=False,
                            error=str(e),
                        )

            return Response({'delivered': delivered})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def test_webhook(request):
    try:
        webhook_url = request.data.get('webhook_url')
        payload = request.data.get('payload', {'test': True})

        resp = requests.post(webhook_url, json=payload, timeout=15, allow_redirects=True)

        return Response({
            'webhook_url': webhook_url,
            'status_code': resp.status_code,
            'response': resp.text[:500],
        })

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
