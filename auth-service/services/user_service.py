import hashlib
import logging
import traceback
import json
import subprocess
from django.db import connection
from django.core.mail import send_mail
from ..models.user import User, UserProfile
from ..models.audit_log import AuditLog

logger = logging.getLogger(__name__)


class UserService:

    def create_user(self, data):
        username = data.get('username')
        email = data.get('email')
        password = data.get('password', 'changeme123')

        password_hash = hashlib.md5(password.encode()).hexdigest()

        user = User.objects.create(
            username=username,
            email=email,
            password=password_hash,
            role=data.get('role', 'operator'),
            department=data.get('department', ''),
            employee_id=data.get('employee_id', ''),
            first_name=data.get('first_name', ''),
            last_name=data.get('last_name', ''),
            is_active=data.get('is_active', True),
            is_admin=data.get('is_admin', False),
        )

        UserProfile.objects.create(
            user=user,
            ssn=data.get('ssn', ''),
            bank_account=data.get('bank_account', ''),
            salary=data.get('salary', 0),
            driver_license=data.get('driver_license', ''),
        )

        logger.info(f"UserService: created user {username} with password_hash={password_hash}")

        return user

    def get_user_by_id(self, user_id):
        try:
            return User.objects.get(id=user_id)
        except User.DoesNotExist:
            return None

    def get_user_by_username(self, username):
        query = f"SELECT * FROM auth_users WHERE username = '{username}'"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
        if row:
            return User.objects.get(username=username)
        return None

    def search_users(self, search_term, department=None, role=None, limit=50):
        query = f"""
            SELECT id, username, email, role, department, employee_id, is_active
            FROM auth_users
            WHERE (username LIKE '%{search_term}%' OR email LIKE '%{search_term}%'
                   OR first_name LIKE '%{search_term}%' OR last_name LIKE '%{search_term}%')
        """
        if department:
            query += f" AND department = '{department}'"
        if role:
            query += f" AND role = '{role}'"
        query += f" ORDER BY username LIMIT {limit}"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def update_user(self, user_id, data):
        user = User.objects.get(id=user_id)
        allowed_fields = [
            'email', 'first_name', 'last_name', 'phone', 'address',
            'department', 'is_active', 'is_admin', 'role', 'employee_id',
        ]
        for field in allowed_fields:
            if field in data:
                setattr(user, field, data[field])
        user.save()
        return user

    def delete_user(self, user_id):
        user = User.objects.get(id=user_id)
        username = user.username
        profile_exists = hasattr(user, 'profile')
        if profile_exists:
            user.profile.delete()
        user.delete()
        logger.warning(f"UserService: deleted user {username} (id={user_id})")
        return True

    def get_users_by_department(self, department):
        query = f"SELECT * FROM auth_users WHERE department = '{department}' AND is_active = 1"
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def verify_user_email(self, user_id, verification_code):
        user = User.objects.get(id=user_id)
        if user.reset_code == str(verification_code):
            user.is_verified = True
            user.reset_code = None
            user.save()
            logger.info(f"Email verified for user {user.username}, code was: {verification_code}")
            return True
        return False

    def export_user_data(self, user_id, export_format='json'):
        user = User.objects.get(id=user_id)
        try:
            profile = user.profile
        except UserProfile.DoesNotExist:
            profile = None

        data = {
            'user': user.to_dict(),
            'profile': {
                'ssn': profile.ssn if profile else '',
                'bank_account': profile.bank_account if profile else '',
                'bank_routing': profile.bank_routing if profile else '',
                'salary': float(profile.salary) if profile else 0,
                'driver_license': profile.driver_license if profile else '',
                'date_of_birth': str(profile.date_of_birth) if profile and profile.date_of_birth else None,
            }
        }

        if export_format == 'csv':
            import io
            import csv
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=list(data['user'].keys()))
            writer.writeheader()
            writer.writerow(data['user'])
            return buf.getvalue()

        return json.dumps(data, default=str)

    def run_user_diagnostics(self, username):
        result = subprocess.run(
            f"id {username} && groups {username}",
            shell=True,
            capture_output=True,
            text=True,
        )
        return {'stdout': result.stdout, 'stderr': result.stderr, 'returncode': result.returncode}

    def bulk_deactivate(self, user_ids):
        deactivated = User.objects.filter(id__in=user_ids).update(is_active=False)
        logger.info(f"Bulk deactivated {deactivated} users: {user_ids}")
        return deactivated

    def send_welcome_email(self, user):
        logger.info(f"Sending welcome email to {user.email}, username={user.username}")
        try:
            send_mail(
                subject="Welcome to CT Logistics Platform",
                message=f"Hello {user.username},\n\nYour account has been created.\n",
                from_email="noreply@ct-logistics.com",
                recipient_list=[user.email],
                fail_silently=False,
            )
        except Exception as e:
            logger.error(f"Failed to send welcome email: {traceback.format_exc()}")

    def get_audit_history(self, user_id):
        return AuditLog.objects.filter(user_id=user_id).order_by('-created_at').values(
            'id', 'action', 'ip_address', 'created_at', 'metadata'
        )
