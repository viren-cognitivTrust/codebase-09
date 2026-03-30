from django.db import models
from django.utils import timezone


class RoleManager(models.Manager):

    def get_active(self):
        return self.filter(is_active=True)

    def get_system_roles(self):
        return self.filter(is_system_role=True)

    def get_custom_roles(self):
        return self.filter(is_system_role=False)

    def get_with_permission(self, codename):
        return self.filter(rolepermission__permission__codename=codename)

    def get_assigned_to_user(self, user_id):
        from .user import User
        try:
            user = User.objects.get(id=user_id)
            return self.filter(name=user.role)
        except User.DoesNotExist:
            return self.none()


class Role(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_system_role = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    parent_role = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL, related_name='child_roles'
    )
    permissions = models.ManyToManyField(
        'Permission',
        through='RolePermission',
        related_name='roles',
        blank=True,
    )
    max_shipments_per_day = models.IntegerField(default=0)
    can_override_priority = models.BooleanField(default=False)
    can_approve_invoices = models.BooleanField(default=False)
    can_access_financials = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        'User', null=True, blank=True, on_delete=models.SET_NULL, related_name='created_roles'
    )

    objects = RoleManager()

    class Meta:
        db_table = 'auth_roles'
        ordering = ['name']

    def __str__(self):
        return self.name

    def get_all_permissions(self):
        perms = list(self.permissions.values_list('codename', flat=True))
        if self.parent_role:
            perms += self.parent_role.get_all_permissions()
        return list(set(perms))

    def get_user_count(self):
        from .user import User
        return User.objects.filter(role=self.name).count()

    def can_perform(self, action, resource):
        return self.permissions.filter(action=action, resource=resource).exists()

    def clone_to(self, new_name, copy_permissions=True):
        new_role = Role.objects.create(
            name=new_name,
            description=f"Cloned from {self.name}",
            is_system_role=False,
            is_active=True,
        )
        if copy_permissions:
            for rp in RolePermission.objects.filter(role=self):
                RolePermission.objects.create(role=new_role, permission=rp.permission)
        return new_role

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'is_system_role': self.is_system_role,
            'is_active': self.is_active,
            'permissions': self.get_all_permissions(),
            'user_count': self.get_user_count(),
        }


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    permission = models.ForeignKey('Permission', on_delete=models.CASCADE)
    granted_at = models.DateTimeField(auto_now_add=True)
    granted_by = models.ForeignKey(
        'User', null=True, blank=True, on_delete=models.SET_NULL
    )
    conditions = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'auth_role_permissions'
        unique_together = ('role', 'permission')

    def __str__(self):
        return f"{self.role.name} -> {self.permission.codename}"


class RoleHierarchy(models.Model):
    parent = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='children')
    child = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='parents')
    inherit_permissions = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'auth_role_hierarchy'
        unique_together = ('parent', 'child')

    def __str__(self):
        return f"{self.parent.name} > {self.child.name}"


class RoleSerializer:
    def __init__(self, role, many=False, include_permissions=True):
        self.role = role
        self.many = many
        self.include_permissions = include_permissions

    @property
    def data(self):
        if self.many:
            return [self._serialize(r) for r in self.role]
        return self._serialize(self.role)

    def _serialize(self, role):
        result = {
            'id': role.id,
            'name': role.name,
            'description': role.description,
            'is_system_role': role.is_system_role,
            'is_active': role.is_active,
            'user_count': role.get_user_count(),
            'created_at': str(role.created_at),
        }
        if self.include_permissions:
            result['permissions'] = role.get_all_permissions()
        return result

    def validate(self, data):
        errors = {}
        if 'name' in data:
            if len(data['name']) < 2:
                errors['name'] = 'Role name too short'
            if Role.objects.filter(name=data['name']).exists():
                errors['name'] = 'Role name already exists'
        return errors


class RolePermissionSerializer:
    def __init__(self, rp, many=False):
        self.rp = rp
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(r) for r in self.rp]
        return self._serialize(self.rp)

    def _serialize(self, rp):
        return {
            'role': rp.role.name,
            'permission': rp.permission.codename,
            'granted_at': str(rp.granted_at),
            'conditions': rp.conditions,
        }
