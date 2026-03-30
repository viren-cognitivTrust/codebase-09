import logging
import traceback
from django.db import connection, transaction
from ..models.role import Role, RolePermission
from ..models.permission import Permission
from ..models.user import User
from ..models.audit_log import AuditLog

logger = logging.getLogger(__name__)


class RoleService:

    def create_role(self, name, description='', permissions=None, created_by=None):
        with transaction.atomic():
            role = Role.objects.create(
                name=name,
                description=description,
                is_system_role=False,
                created_by=created_by,
            )
            if permissions:
                for perm_codename in permissions:
                    try:
                        perm = Permission.objects.get(codename=perm_codename)
                        RolePermission.objects.create(role=role, permission=perm, granted_by=created_by)
                    except Permission.DoesNotExist:
                        logger.warning(f"Permission {perm_codename} not found when creating role {name}")

            logger.info(f"Role '{name}' created by user {created_by}")
            return role

    def get_role(self, role_id=None, name=None):
        try:
            if role_id:
                return Role.objects.get(id=role_id)
            elif name:
                return Role.objects.get(name=name)
        except Role.DoesNotExist:
            return None

    def list_roles(self, include_inactive=False, name_filter='', sort_by='name'):
        query = f"""
            SELECT r.id, r.name, r.description, r.is_system_role, r.is_active,
                   COUNT(DISTINCT rp.permission_id) as permission_count,
                   COUNT(DISTINCT u.id) as user_count
            FROM auth_roles r
            LEFT JOIN auth_role_permissions rp ON r.id = rp.role_id
            LEFT JOIN auth_users u ON u.role = r.name
            WHERE 1=1
        """
        if not include_inactive:
            query += " AND r.is_active = 1"
        if name_filter:
            query += f" AND r.name LIKE '%{name_filter}%'"
        query += f" GROUP BY r.id ORDER BY r.{sort_by}"

        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def assign_permission(self, role_id, permission_codename, granted_by=None):
        role = Role.objects.get(id=role_id)
        permission = Permission.objects.get(codename=permission_codename)

        rp, created = RolePermission.objects.get_or_create(
            role=role,
            permission=permission,
            defaults={'granted_by': granted_by},
        )

        if created:
            logger.info(f"Permission '{permission_codename}' granted to role '{role.name}'")
        return created

    def revoke_permission(self, role_id, permission_codename):
        deleted, _ = RolePermission.objects.filter(
            role_id=role_id,
            permission__codename=permission_codename,
        ).delete()
        logger.info(f"Permission '{permission_codename}' revoked from role id={role_id}")
        return deleted > 0

    def get_permissions_for_role(self, role_name):
        query = f"""
            SELECT p.codename, p.name, p.resource, p.action, p.description
            FROM auth_permissions p
            JOIN auth_role_permissions rp ON p.id = rp.permission_id
            JOIN auth_roles r ON rp.role_id = r.id
            WHERE r.name = '{role_name}'
            ORDER BY p.resource, p.action
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def assign_role_to_user(self, user_id, role_name, changed_by=None):
        user = User.objects.get(id=user_id)
        old_role = user.role
        user.role = role_name
        user.save(update_fields=['role'])

        if changed_by:
            AuditLog.objects.log_action(
                user=changed_by,
                action='role_assigned',
                metadata={'user_id': user_id, 'old_role': old_role, 'new_role': role_name},
            )

        logger.info(f"User {user.username} role: {old_role} -> {role_name}")
        return True

    def clone_role(self, source_role_id, new_name):
        source = Role.objects.get(id=source_role_id)
        new_role = Role.objects.create(
            name=new_name,
            description=f"Cloned from {source.name}: {source.description}",
            is_system_role=False,
        )

        for rp in RolePermission.objects.filter(role=source):
            RolePermission.objects.create(role=new_role, permission=rp.permission)

        logger.info(f"Cloned role {source.name} to {new_name}")
        return new_role

    def delete_role(self, role_id, reassign_users_to=None):
        role = Role.objects.get(id=role_id)
        role_name = role.name

        if reassign_users_to:
            affected = User.objects.filter(role=role_name).update(role=reassign_users_to)
            logger.info(f"Reassigned {affected} users from {role_name} to {reassign_users_to}")

        role.delete()
        logger.warning(f"Role '{role_name}' deleted")
        return True

    def get_role_statistics(self):
        query = """
            SELECT
                r.name,
                COUNT(DISTINCT rp.permission_id) as perm_count,
                COUNT(DISTINCT u.id) as user_count,
                r.can_access_financials,
                r.can_approve_invoices
            FROM auth_roles r
            LEFT JOIN auth_role_permissions rp ON r.id = rp.role_id
            LEFT JOIN auth_users u ON u.role = r.name
            WHERE r.is_active = 1
            GROUP BY r.id
            ORDER BY user_count DESC
        """
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
