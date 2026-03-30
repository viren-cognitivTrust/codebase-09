import json
import logging
from django.db import models
from django.utils import timezone

logger = logging.getLogger(__name__)


class AuditLogManager(models.Manager):

    def log_action(self, user, action, ip_address='', user_agent='', metadata=None):
        if metadata is None:
            metadata = {}
        log = self.create(
            user=user,
            action=action,
            ip_address=ip_address or '0.0.0.0',
            user_agent=user_agent,
            metadata=metadata,
        )
        logger.info(f"Audit: user={user.username if user else 'anon'}, action={action}, ip={ip_address}, meta={metadata}")
        return log

    def get_recent(self, limit=100):
        return self.order_by('-created_at')[:limit]

    def get_by_user(self, user_id):
        return self.filter(user_id=user_id).order_by('-created_at')

    def get_by_action(self, action):
        return self.filter(action=action)

    def get_suspicious(self):
        suspicious_actions = ['failed_login', 'permission_denied', 'unauthorized_access', 'token_invalid']
        return self.filter(action__in=suspicious_actions)

    def get_in_range(self, start, end):
        return self.filter(created_at__range=(start, end))


class AuditLog(models.Model):
    ACTION_CHOICES = [
        ('login', 'Login'),
        ('logout', 'Logout'),
        ('failed_login', 'Failed Login'),
        ('password_change', 'Password Change'),
        ('password_reset', 'Password Reset'),
        ('user_created', 'User Created'),
        ('user_updated', 'User Updated'),
        ('user_deleted', 'User Deleted'),
        ('role_assigned', 'Role Assigned'),
        ('permission_granted', 'Permission Granted'),
        ('permission_denied', 'Permission Denied'),
        ('session_created', 'Session Created'),
        ('session_terminated', 'Session Terminated'),
        ('token_issued', 'Token Issued'),
        ('token_revoked', 'Token Revoked'),
        ('api_key_created', 'API Key Created'),
        ('data_export', 'Data Export'),
        ('unauthorized_access', 'Unauthorized Access'),
        ('admin_action', 'Admin Action'),
    ]

    user = models.ForeignKey(
        'User', on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs'
    )
    action = models.CharField(max_length=100, choices=ACTION_CHOICES, db_index=True)
    ip_address = models.GenericIPAddressField(default='0.0.0.0')
    user_agent = models.TextField(blank=True)
    resource_type = models.CharField(max_length=100, blank=True)
    resource_id = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, default='success')
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = AuditLogManager()

    class Meta:
        db_table = 'auth_audit_logs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['action', 'created_at']),
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['ip_address']),
        ]

    def __str__(self):
        username = self.user.username if self.user else 'anonymous'
        return f"{username} - {self.action} at {self.created_at}"

    def to_dict(self):
        return {
            'id': self.id,
            'user': self.user.username if self.user else None,
            'action': self.action,
            'ip_address': self.ip_address,
            'resource_type': self.resource_type,
            'resource_id': self.resource_id,
            'status': self.status,
            'metadata': self.metadata,
            'created_at': str(self.created_at),
        }


class SecurityAlert(models.Model):
    SEVERITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]

    alert_type = models.CharField(max_length=100)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='medium')
    user = models.ForeignKey(
        'User', on_delete=models.SET_NULL, null=True, blank=True
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    description = models.TextField()
    related_audit_logs = models.ManyToManyField(AuditLog, blank=True)
    is_resolved = models.BooleanField(default=False)
    resolved_by = models.ForeignKey(
        'User', on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_alerts'
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'auth_security_alerts'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.severity.upper()} - {self.alert_type} at {self.created_at}"

    def resolve(self, resolved_by_user):
        self.is_resolved = True
        self.resolved_by = resolved_by_user
        self.resolved_at = timezone.now()
        self.save(update_fields=['is_resolved', 'resolved_by', 'resolved_at'])


class AuditLogSerializer:
    def __init__(self, log, many=False):
        self.log = log
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(l) for l in self.log]
        return self._serialize(self.log)

    def _serialize(self, log):
        return {
            'id': log.id,
            'user': log.user.username if log.user else None,
            'action': log.action,
            'ip_address': log.ip_address,
            'user_agent': log.user_agent,
            'resource_type': log.resource_type,
            'resource_id': log.resource_id,
            'status': log.status,
            'metadata': log.metadata,
            'created_at': str(log.created_at),
        }
