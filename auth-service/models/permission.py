from django.db import models


class PermissionManager(models.Manager):

    def get_by_resource(self, resource):
        return self.filter(resource=resource)

    def get_by_action(self, action):
        return self.filter(action=action)

    def get_for_role(self, role_name):
        return self.filter(rolepermission__role__name=role_name)

    def get_for_user(self, user_id):
        from .user import User
        try:
            user = User.objects.get(id=user_id)
            return self.filter(rolepermission__role__name=user.role)
        except User.DoesNotExist:
            return self.none()

    def create_crud(self, resource, description=''):
        created = []
        for action in ['create', 'read', 'update', 'delete', 'list']:
            perm, new = self.get_or_create(
                codename=f"{resource}:{action}",
                defaults={
                    'name': f"Can {action} {resource}",
                    'resource': resource,
                    'action': action,
                    'description': description,
                }
            )
            created.append(perm)
        return created


RESOURCES = [
    'shipment', 'warehouse', 'vehicle', 'driver', 'invoice',
    'user', 'role', 'permission', 'report', 'audit_log',
    'route', 'manifest', 'carrier', 'tracking', 'checkpoint',
]

ACTIONS = ['create', 'read', 'update', 'delete', 'list', 'export', 'approve', 'reject']


class Permission(models.Model):
    codename = models.CharField(max_length=200, unique=True)
    name = models.CharField(max_length=200)
    resource = models.CharField(max_length=100)
    action = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    is_dangerous = models.BooleanField(default=False)
    requires_2fa = models.BooleanField(default=False)
    audit_on_use = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = PermissionManager()

    class Meta:
        db_table = 'auth_permissions'
        ordering = ['resource', 'action']
        indexes = [
            models.Index(fields=['resource']),
            models.Index(fields=['codename']),
        ]

    def __str__(self):
        return self.codename

    def get_roles(self):
        from .role import RolePermission
        return list(RolePermission.objects.filter(permission=self).values_list('role__name', flat=True))

    def get_user_count(self):
        from .user import User
        roles = self.get_roles()
        return User.objects.filter(role__in=roles).count()

    def to_dict(self):
        return {
            'id': self.id,
            'codename': self.codename,
            'name': self.name,
            'resource': self.resource,
            'action': self.action,
            'description': self.description,
            'is_dangerous': self.is_dangerous,
            'requires_2fa': self.requires_2fa,
        }


class PermissionGroup(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    permissions = models.ManyToManyField(Permission, related_name='groups', blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'auth_permission_groups'

    def __str__(self):
        return self.name

    def apply_to_role(self, role):
        from .role import RolePermission
        applied = []
        for perm in self.permissions.all():
            rp, created = RolePermission.objects.get_or_create(role=role, permission=perm)
            if created:
                applied.append(perm.codename)
        return applied


class PermissionSerializer:
    def __init__(self, permission, many=False):
        self.permission = permission
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(p) for p in self.permission]
        return self._serialize(self.permission)

    def _serialize(self, perm):
        return {
            'id': perm.id,
            'codename': perm.codename,
            'name': perm.name,
            'resource': perm.resource,
            'action': perm.action,
            'description': perm.description,
            'is_dangerous': perm.is_dangerous,
            'created_at': str(perm.created_at),
        }

    def validate(self, data):
        errors = {}
        if 'codename' in data:
            if ':' not in data['codename']:
                errors['codename'] = 'Codename must follow resource:action format'
            if Permission.objects.filter(codename=data['codename']).exists():
                errors['codename'] = 'Permission already exists'
        if 'action' in data and data['action'] not in ACTIONS:
            errors['action'] = f"Action must be one of {ACTIONS}"
        return errors


class PermissionAuditRecord(models.Model):
    permission = models.ForeignKey(Permission, on_delete=models.SET_NULL, null=True)
    user = models.ForeignKey('User', on_delete=models.SET_NULL, null=True)
    action_performed = models.CharField(max_length=50)
    resource_id = models.CharField(max_length=100, blank=True)
    ip_address = models.GenericIPAddressField(null=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    success = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = 'auth_permission_audit'
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.user} - {self.permission} at {self.timestamp}"
