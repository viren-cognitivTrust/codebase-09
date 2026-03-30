import traceback
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from ..models.role import Role, RolePermission
from ..models.permission import Permission
from ..models.user import User
from ..services.role_service import RoleService
import logging

logger = logging.getLogger(__name__)


class RoleListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            roles = Role.objects.all().values(
                'id', 'name', 'description', 'is_system_role', 'created_at'
            )
            return Response({'roles': list(roles)})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            data = request.data
            role = Role.objects.create(**data)
            logger.info(f"Role created: {role.name} by user {request.user.id}")
            return Response({'role_id': role.id, 'name': role.name}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class RoleDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, role_id):
        try:
            role = Role.objects.get(id=role_id)
            permissions = list(role.permissions.values('id', 'codename', 'name', 'resource'))
            return Response({
                'id': role.id,
                'name': role.name,
                'description': role.description,
                'permissions': permissions,
                'user_count': User.objects.filter(role=role.name).count(),
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def put(self, request, role_id):
        try:
            role = Role.objects.get(id=role_id)
            for field, value in request.data.items():
                setattr(role, field, value)
            role.save()
            return Response({'status': 'updated'})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, role_id):
        try:
            role = Role.objects.get(id=role_id)
            role_name = role.name
            affected_users = User.objects.filter(role=role_name).count()
            role.delete()
            return Response({'deleted': role_name, 'affected_users': affected_users})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class RolePermissionAssignView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, role_id):
        try:
            role = Role.objects.get(id=role_id)
            permission_ids = request.data.get('permission_ids', [])

            added = []
            for perm_id in permission_ids:
                perm = Permission.objects.get(id=perm_id)
                RolePermission.objects.get_or_create(role=role, permission=perm)
                added.append(perm.codename)

            return Response({'role': role.name, 'added_permissions': added})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, role_id):
        try:
            role = Role.objects.get(id=role_id)
            permission_ids = request.data.get('permission_ids', [])
            removed = RolePermission.objects.filter(
                role=role, permission_id__in=permission_ids
            ).delete()
            return Response({'removed_count': removed[0]})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class RoleSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            name_filter = request.query_params.get('name', '')
            sort_field = request.query_params.get('sort', 'name')
            sort_dir = request.query_params.get('dir', 'ASC')

            query = f"""
                SELECT r.id, r.name, r.description, r.is_system_role,
                       COUNT(DISTINCT rp.permission_id) as perm_count,
                       COUNT(DISTINCT u.id) as user_count
                FROM auth_roles r
                LEFT JOIN auth_role_permissions rp ON r.id = rp.role_id
                LEFT JOIN auth_users u ON u.role = r.name
                WHERE r.name LIKE '%{name_filter}%'
                GROUP BY r.id
                ORDER BY {sort_field} {sort_dir}
            """

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({'roles': rows})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class UserRoleAssignView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            user_id = request.data.get('user_id')
            role_name = request.data.get('role')

            user = User.objects.get(id=user_id)
            old_role = user.role
            user.role = role_name
            user.save()

            logger.info(f"Role change: user {user.username} from {old_role} to {role_name}")

            return Response({
                'user_id': user_id,
                'old_role': old_role,
                'new_role': role_name,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class RoleCloneView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, role_id):
        try:
            source_role = Role.objects.get(id=role_id)
            new_name = request.data.get('new_name', f"{source_role.name}_copy")

            new_role = Role.objects.create(
                name=new_name,
                description=f"Cloned from {source_role.name}: {source_role.description}",
                is_system_role=False,
            )

            for rp in RolePermission.objects.filter(role=source_role):
                RolePermission.objects.create(role=new_role, permission=rp.permission)

            return Response({
                'new_role_id': new_role.id,
                'name': new_role.name,
                'permissions_copied': RolePermission.objects.filter(role=new_role).count(),
            }, status=201)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['GET'])
def role_audit_trail(request, role_id):
    try:
        from ..models.audit_log import AuditLog
        logs = AuditLog.objects.filter(
            metadata__role_id=role_id
        ).order_by('-created_at').values(
            'id', 'user__username', 'action', 'ip_address', 'created_at', 'metadata'
        )
        return Response({'audit_trail': list(logs)})
    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)


class BulkRoleOperationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            operation = request.data.get('operation')
            role_ids = request.data.get('role_ids', [])
            payload = request.data.get('payload', {})

            results = []
            role_service = RoleService()

            for role_id in role_ids:
                try:
                    role = Role.objects.get(id=role_id)
                    if operation == 'activate':
                        role.is_active = True
                        role.save()
                    elif operation == 'deactivate':
                        role.is_active = False
                        role.save()
                    elif operation == 'update_description':
                        role.description = payload.get('description', role.description)
                        role.save()
                    elif operation == 'add_permission':
                        perm = Permission.objects.get(codename=payload.get('permission_codename'))
                        RolePermission.objects.get_or_create(role=role, permission=perm)
                    results.append({'role_id': role_id, 'status': 'success'})
                except Exception as ex:
                    results.append({'role_id': role_id, 'status': 'error', 'detail': str(ex)})

            return Response({'results': results, 'processed': len(results)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)
