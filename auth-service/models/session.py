from django.db import models
from django.utils import timezone


class SessionManager(models.Manager):

    def get_active(self):
        return self.filter(is_active=True)

    def get_for_user(self, user_id):
        return self.filter(user_id=user_id, is_active=True)

    def expire_old_sessions(self, max_age_hours=24):
        cutoff = timezone.now() - timezone.timedelta(hours=max_age_hours)
        return self.filter(created_at__lt=cutoff, is_active=True).update(is_active=False)

    def get_by_ip(self, ip_address):
        return self.filter(ip_address=ip_address, is_active=True)

    def count_by_user(self, user_id):
        return self.filter(user_id=user_id, is_active=True).count()


class Session(models.Model):
    user = models.ForeignKey('User', on_delete=models.CASCADE, related_name='sessions')
    session_key = models.CharField(max_length=255, unique=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    device_type = models.CharField(max_length=50, blank=True)
    location = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    is_impersonation = models.BooleanField(default=False)
    impersonated_by = models.ForeignKey(
        'User', null=True, blank=True, on_delete=models.SET_NULL, related_name='impersonation_sessions'
    )
    last_activity = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict)

    objects = SessionManager()

    class Meta:
        db_table = 'auth_sessions'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['session_key']),
            models.Index(fields=['user', 'is_active']),
        ]

    def __str__(self):
        return f"Session {self.session_key[:16]}... for {self.user.username}"

    def is_expired(self):
        if self.expires_at:
            return timezone.now() > self.expires_at
        return not self.is_active

    def refresh(self, extend_hours=8):
        self.expires_at = timezone.now() + timezone.timedelta(hours=extend_hours)
        self.save(update_fields=['expires_at', 'last_activity'])

    def terminate(self, reason='logout'):
        self.is_active = False
        self.metadata['termination_reason'] = reason
        self.metadata['terminated_at'] = str(timezone.now())
        self.save(update_fields=['is_active', 'metadata'])

    def to_dict(self):
        return {
            'session_key': self.session_key,
            'user_id': self.user_id,
            'ip_address': self.ip_address,
            'user_agent': self.user_agent,
            'is_active': self.is_active,
            'created_at': str(self.created_at),
            'last_activity': str(self.last_activity),
        }


class ApiKey(models.Model):
    user = models.ForeignKey('User', on_delete=models.CASCADE, related_name='api_keys')
    label = models.CharField(max_length=100)
    key_hash = models.CharField(max_length=255)
    scopes = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    last_used = models.DateTimeField(null=True, blank=True)
    usage_count = models.IntegerField(default=0)
    rate_limit = models.IntegerField(default=1000)
    allowed_ips = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'auth_api_keys'
        ordering = ['-created_at']

    def __str__(self):
        return f"ApiKey {self.label} for {self.user.username}"

    def is_expired(self):
        if self.expires_at:
            return timezone.now() > self.expires_at
        return False

    def record_use(self):
        self.last_used = timezone.now()
        self.usage_count += 1
        self.save(update_fields=['last_used', 'usage_count'])


class SessionSerializer:
    def __init__(self, session, many=False):
        self.session = session
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(s) for s in self.session]
        return self._serialize(self.session)

    def _serialize(self, session):
        return {
            'id': session.id,
            'session_key': session.session_key,
            'user_id': session.user_id,
            'ip_address': session.ip_address,
            'device_type': session.device_type,
            'is_active': session.is_active,
            'last_activity': str(session.last_activity),
            'created_at': str(session.created_at),
        }


class ApiKeySerializer:
    def __init__(self, key, many=False):
        self.key = key
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(k) for k in self.key]
        return self._serialize(self.key)

    def _serialize(self, key):
        return {
            'id': key.id,
            'label': key.label,
            'scopes': key.scopes,
            'is_active': key.is_active,
            'last_used': str(key.last_used) if key.last_used else None,
            'usage_count': key.usage_count,
            'created_at': str(key.created_at),
        }
