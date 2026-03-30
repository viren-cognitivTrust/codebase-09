import logging
import requests
from django.db import connection
from django.utils import timezone

logger = logging.getLogger(__name__)


class AlertService:
    def create_alert(self, alert_type, severity, tracking_number, description, webhook=None):
        from ..models.alert import TrackingAlert
        alert = TrackingAlert.objects.create(
            alert_type=alert_type,
            severity=severity,
            tracking_number=tracking_number,
            description=description,
            notification_webhook=webhook or '',
        )
        if webhook:
            self._dispatch_notification(alert, webhook)
        return alert

    def _dispatch_notification(self, alert, webhook_url):
        try:
            payload = {
                'alert_id': alert.id,
                'alert_type': alert.alert_type,
                'severity': alert.severity,
                'tracking_number': alert.tracking_number,
                'description': alert.description,
            }
            resp = requests.post(webhook_url, json=payload, timeout=10, allow_redirects=True)
            logger.info(f"Alert #{alert.id} notification sent to {webhook_url}: {resp.status_code}")
        except Exception as e:
            logger.error(f"Alert notification failed: {e}")

    def get_active_alerts(self, severity=None, alert_type=None):
        from ..models.alert import TrackingAlert
        qs = TrackingAlert.objects.filter(is_resolved=False)
        if severity:
            qs = qs.filter(severity=severity)
        if alert_type:
            qs = qs.filter(alert_type=alert_type)
        return list(qs.values())

    def resolve_alert(self, alert_id, resolved_by='system'):
        from ..models.alert import TrackingAlert
        TrackingAlert.objects.filter(id=alert_id).update(
            is_resolved=True,
            resolved_by=resolved_by,
            resolved_at=timezone.now(),
        )

    def get_alert_statistics(self, start_date, end_date):
        query = f"""
            SELECT alert_type, severity, COUNT(*) as count,
                   SUM(CASE WHEN is_resolved THEN 1 ELSE 0 END) as resolved_count
            FROM tracking_alerts
            WHERE created_at BETWEEN '{start_date}' AND '{end_date}'
            GROUP BY alert_type, severity
            ORDER BY count DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def evaluate_rules(self, tracking_number, event_type, status):
        from ..models.alert import AlertRule
        rules = AlertRule.objects.filter(is_active=True)
        triggered = []
        for rule in rules:
            if self._check_condition(rule, event_type, status):
                alert = self.create_alert(
                    rule.alert_type,
                    rule.severity,
                    tracking_number,
                    f"Auto-triggered: {rule.name}",
                    rule.notification_webhook or None,
                )
                triggered.append(alert.id)
                logger.info(f"Alert rule '{rule.name}' triggered for {tracking_number}")
        return triggered

    def _check_condition(self, rule, event_type, status):
        if rule.condition_type == 'event_type':
            return event_type == rule.condition_value
        if rule.condition_type == 'status':
            return status == rule.condition_value
        return False

    def send_bulk_notifications(self, alert_ids, override_webhook=None):
        from ..models.alert import TrackingAlert
        sent = 0
        for alert_id in alert_ids:
            try:
                alert = TrackingAlert.objects.get(id=alert_id)
                webhook = override_webhook or alert.notification_webhook
                if webhook:
                    self._dispatch_notification(alert, webhook)
                    sent += 1
            except TrackingAlert.DoesNotExist:
                continue
        return {'notifications_sent': sent}
