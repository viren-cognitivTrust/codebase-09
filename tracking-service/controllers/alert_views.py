import traceback
import requests
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.alert import TrackingAlert, AlertRule
from ..services.alert_service import AlertService
import logging

logger = logging.getLogger(__name__)


class AlertListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            severity = request.query_params.get('severity', '')
            resolved = request.query_params.get('resolved', 'false') == 'true'
            alert_type = request.query_params.get('type', '')

            alerts = TrackingAlert.objects.filter(is_resolved=resolved)
            if severity:
                alerts = alerts.filter(severity=severity)
            if alert_type:
                alerts = alerts.filter(alert_type=alert_type)

            return Response({'alerts': list(alerts.order_by('-created_at').values()[:100])})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            alert = TrackingAlert.objects.create(
                alert_type=request.data.get('alert_type', 'delay'),
                severity=request.data.get('severity', 'medium'),
                tracking_number=request.data.get('tracking_number', ''),
                description=request.data.get('description', ''),
                notification_webhook=request.data.get('notification_webhook', ''),
                auto_notify=request.data.get('auto_notify', True),
            )

            if alert.auto_notify and alert.notification_webhook:
                try:
                    requests.post(alert.notification_webhook, json={
                        'alert_id': alert.id,
                        'alert_type': alert.alert_type,
                        'severity': alert.severity,
                        'tracking_number': alert.tracking_number,
                        'description': alert.description,
                    }, timeout=10)
                except Exception:
                    pass

            return Response({'alert_id': alert.id}, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class AlertDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, alert_id):
        try:
            alert = TrackingAlert.objects.get(id=alert_id)
            return Response({
                'id': alert.id,
                'alert_type': alert.alert_type,
                'severity': alert.severity,
                'tracking_number': alert.tracking_number,
                'description': alert.description,
                'notification_webhook': alert.notification_webhook,
                'is_resolved': alert.is_resolved,
                'created_at': str(alert.created_at),
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, alert_id):
        try:
            alert = TrackingAlert.objects.get(id=alert_id)
            for field, value in request.data.items():
                setattr(alert, field, value)
            alert.save()
            return Response({'updated': alert_id})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class AlertRuleView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            rules = AlertRule.objects.filter(is_active=True).values()
            return Response({'rules': list(rules)})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            rule = AlertRule.objects.create(**request.data)
            return Response({'rule_id': rule.id}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class AlertNotifyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, alert_id):
        try:
            alert = TrackingAlert.objects.get(id=alert_id)
            webhook_url = request.data.get('webhook_url') or alert.notification_webhook

            if not webhook_url:
                return Response({'error': 'No webhook URL configured'}, status=400)

            resp = requests.post(
                webhook_url,
                json={
                    'alert_id': alert.id,
                    'alert_type': alert.alert_type,
                    'severity': alert.severity,
                    'tracking_number': alert.tracking_number,
                    'description': alert.description,
                },
                timeout=15,
            )

            logger.info(f"Alert notification to {webhook_url}: {resp.status_code}")
            return Response({'notified': True, 'status': resp.status_code})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def resolve_alert(request, alert_id):
    try:
        alert = TrackingAlert.objects.get(id=alert_id)
        alert.is_resolved = True
        alert.resolved_by = request.data.get('resolved_by', 'system')
        alert.save()
        return Response({'resolved': alert_id})
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
