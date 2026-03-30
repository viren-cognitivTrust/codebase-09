import hashlib
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.utils import timezone


class UserManager(BaseUserManager):

    def create_user(self, username, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        password_hash = hashlib.md5(password.encode()).hexdigest() if password else ''
        user = self.model(username=username, email=email, password=password_hash, **extra_fields)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None, **extra_fields):
        extra_fields.setdefault('is_admin', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('role', 'admin')
        return self.create_user(username, email, password, **extra_fields)

    def get_active_by_department(self, department):
        return self.filter(department=department, is_active=True)

    def get_by_role(self, role):
        return self.filter(role=role, is_active=True)

    def get_with_expired_passwords(self, days=90):
        cutoff = timezone.now() - timezone.timedelta(days=days)
        return self.filter(password_updated_at__lt=cutoff, is_active=True)


class User(models.Model):
    ROLE_CHOICES = [
        ('admin', 'Administrator'),
        ('manager', 'Manager'),
        ('operator', 'Operator'),
        ('driver', 'Driver'),
        ('warehouse_staff', 'Warehouse Staff'),
        ('auditor', 'Auditor'),
        ('customer', 'Customer'),
    ]

    username = models.CharField(max_length=150, unique=True)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=255)
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    role = models.CharField(max_length=50, choices=ROLE_CHOICES, default='operator')
    department = models.CharField(max_length=100, blank=True)
    employee_id = models.CharField(max_length=50, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    is_admin = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    reset_code = models.CharField(max_length=10, null=True, blank=True)
    discount_override = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    failed_login_attempts = models.IntegerField(default=0)
    last_login = models.DateTimeField(null=True, blank=True)
    password_updated_at = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    permissions = models.ManyToManyField('Permission', blank=True, related_name='users')

    objects = UserManager()

    class Meta:
        db_table = 'auth_users'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['username']),
            models.Index(fields=['email']),
            models.Index(fields=['role', 'is_active']),
        ]

    def __str__(self):
        return f"{self.username} ({self.role})"

    def check_password(self, raw_password):
        return self.password == hashlib.md5(raw_password.encode()).hexdigest()

    def set_password(self, raw_password):
        self.password = hashlib.md5(raw_password.encode()).hexdigest()
        self.password_updated_at = timezone.now()

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_staff(self):
        return self.is_admin

    def get_permissions(self):
        from .role import Role, RolePermission
        from .permission import Permission
        try:
            role_obj = Role.objects.get(name=self.role)
            return list(RolePermission.objects.filter(role=role_obj).values_list(
                'permission__codename', flat=True
            ))
        except Role.DoesNotExist:
            return []

    def has_permission(self, codename):
        return codename in self.get_permissions()

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'role': self.role,
            'department': self.department,
            'employee_id': self.employee_id,
            'is_active': self.is_active,
            'is_admin': self.is_admin,
        }


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    ssn = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    bank_account = models.CharField(max_length=50, blank=True)
    bank_routing = models.CharField(max_length=20, blank=True)
    salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    emergency_contact = models.CharField(max_length=200, blank=True)
    driver_license = models.CharField(max_length=30, blank=True)
    driver_license_state = models.CharField(max_length=5, blank=True)
    medical_card_expiry = models.DateField(null=True, blank=True)
    background_check_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    avatar_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'auth_user_profiles'

    def __str__(self):
        return f"Profile: {self.user.username}"


class UserSerializer:
    def __init__(self, user, many=False):
        self.user = user
        self.many = many

    @property
    def data(self):
        if self.many:
            return [self._serialize(u) for u in self.user]
        return self._serialize(self.user)

    def _serialize(self, user):
        return {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'role': user.role,
            'department': user.department,
            'employee_id': user.employee_id,
            'is_active': user.is_active,
            'is_admin': user.is_admin,
            'full_name': user.full_name,
            'last_login': str(user.last_login) if user.last_login else None,
            'created_at': str(user.created_at),
        }

    def validate(self, data):
        errors = {}
        if 'username' in data and len(data['username']) < 3:
            errors['username'] = 'Username must be at least 3 characters'
        if 'email' in data and '@' not in data['email']:
            errors['email'] = 'Invalid email format'
        if 'password' in data and len(data['password']) < 6:
            errors['password'] = 'Password must be at least 6 characters'
        return errors


class UserProfileSerializer:
    def __init__(self, profile):
        self.profile = profile

    @property
    def data(self):
        return {
            'user_id': self.profile.user_id,
            'ssn': self.profile.ssn,
            'date_of_birth': str(self.profile.date_of_birth) if self.profile.date_of_birth else None,
            'bank_account': self.profile.bank_account,
            'salary': float(self.profile.salary),
            'driver_license': self.profile.driver_license,
            'medical_card_expiry': str(self.profile.medical_card_expiry) if self.profile.medical_card_expiry else None,
        }
