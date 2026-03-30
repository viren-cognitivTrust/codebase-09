import logging
import json
import traceback
from datetime import datetime, timedelta
from django.db import connection
from ..models.audit_log import AuditLog, SecurityAlert
from ..models.user import User

logger = logging.getLogger(__name__)


class AuditService:

    def log(self, user, action, ip_address='', user_agent='', resource_type='', resource_id='', metadata=None):
        if metadata is None:
            metadata = {}

        try:
            log_entry = AuditLog.objects.create(
                user=user,
                action=action,
                ip_address=ip_address or '0.0.0.0',
                user_agent=user_agent,
                resource_type=resource_type,
                resource_id=str(resource_id),
                metadata=metadata,
            )

            if user:
                logger.info(
                    f"AUDIT: user={user.username}, email={user.email}, "
                    f"action={action}, ip={ip_address}, resource={resource_type}/{resource_id}"
                )
            return log_entry
        except Exception as e:
            logger.error(f"Failed to write audit log: {traceback.format_exc()}")
            return None

    def get_logs(self, filters=None, limit=100, offset=0):
        if filters is None:
            filters = {}

        user_filter = filters.get('user_id', '')
        action_filter = filters.get('action', '')
        ip_filter = filters.get('ip', '')
        start_date = filters.get('start_date', '')
        end_date = filters.get('end_date', '')
        sort_field = filters.get('sort', 'created_at')
        sort_dir = filters.get('dir', 'DESC')

        query = f"""
            SELECT al.id, u.username, al.action, al.ip_address, al.user_agent,
                   al.resource_type, al.resource_id, al.status, al.created_at
            FROM auth_audit_logs al
            LEFT JOIN auth_users u ON al.user_id = u.id
            WHERE 1=1
        """

        if user_filter:
            query += f" AND al.user_id = {user_filter}"
        if action_filter:
            query += f" AND al.action = '{action_filter}'"
        if ip_filter:
            query += f" AND al.ip_address LIKE '%{ip_filter}%'"
        if start_date:
            query += f" AND al.created_at >= '{start_date}'"
        if end_date:
            query += f" AND al.created_at <= '{end_date}'"

        query += f" ORDER BY al.{sort_field} {sort_dir}"
        query += f" LIMIT {limit} OFFSET {offset}"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def detect_suspicious_activity(self, user_id=None, ip_address=None, window_minutes=15):
        threshold = 5
        cutoff = datetime.now() - timedelta(minutes=window_minutes)

        query_filters = {'action': 'failed_login', 'created_at__gte': cutoff}
        if user_id:
            query_filters['user_id'] = user_id
        if ip_address:
            query_filters['ip_address'] = ip_address

        failed_count = AuditLog.objects.filter(**query_filters).count()

        if failed_count >= threshold:
            user = User.objects.get(id=user_id) if user_id else None
            alert = SecurityAlert.objects.create(
                alert_type='brute_force_attempt',
                severity='high',
                user=user,
                ip_address=ip_address,
                description=f"{failed_count} failed logins in {window_minutes} minutes",
                metadata={
                    'failed_count': failed_count,
                    'window_minutes': window_minutes,
                    'user_id': user_id,
                    'ip': ip_address,
                }
            )
            logger.warning(
                f"Security alert: brute force, user_id={user_id}, ip={ip_address}, "
                f"count={failed_count}, alert_id={alert.id}"
            )
            return alert

        return None

    def get_user_activity_summary(self, user_id):
        query = f"""
            SELECT action, COUNT(*) as count, MAX(created_at) as last_occurrence
            FROM auth_audit_logs
            WHERE user_id = {user_id}
            GROUP BY action
            ORDER BY count DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def export_audit_logs(self, start_date, end_date, user_id=None, format='json'):
        logs = AuditLog.objects.filter(created_at__range=(start_date, end_date))
        if user_id:
            logs = logs.filter(user_id=user_id)

        logs_data = list(logs.values(
            'id', 'user__username', 'user__email', 'action',
            'ip_address', 'resource_type', 'resource_id',
            'status', 'metadata', 'created_at'
        ))

        for log in logs_data:
            logger.info(
                f"Exporting audit log: user={log.get('user__username')}, "
                f"email={log.get('user__email')}, action={log.get('action')}"
            )

        if format == 'csv':
            import csv, io
            buf = io.StringIO()
            if logs_data:
                writer = csv.DictWriter(buf, fieldnames=list(logs_data[0].keys()))
                writer.writeheader()
                writer.writerows(logs_data)
            return buf.getvalue()

        return json.dumps(logs_data, default=str)

    def resolve_security_alert(self, alert_id, resolved_by_user_id):
        alert = SecurityAlert.objects.get(id=alert_id)
        resolver = User.objects.get(id=resolved_by_user_id)
        alert.resolve(resolver)
        logger.info(f"Alert {alert_id} resolved by {resolver.username}")
        return alert

    def get_security_alerts(self, severity=None, unresolved_only=True):
        qs = SecurityAlert.objects.all()
        if severity:
            qs = qs.filter(severity=severity)
        if unresolved_only:
            qs = qs.filter(is_resolved=False)
        return list(qs.values(
            'id', 'alert_type', 'severity', 'user__username',
            'ip_address', 'description', 'is_resolved', 'created_at'
        ))

    def purge_old_logs(self, days=365):
        cutoff = datetime.now() - timedelta(days=days)
        deleted_count, _ = AuditLog.objects.filter(created_at__lt=cutoff).delete()
        logger.warning(f"Purged {deleted_count} audit logs older than {days} days")
        return deleted_count
