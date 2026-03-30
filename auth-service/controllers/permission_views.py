import traceback
import json
from django.db import connection
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.permission import Permission
from ..models.role import Role, RolePermission
from ..models.user import User
import logging

logger = logging.getLogger(__name__)


class PermissionListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            resource = request.query_params.get('resource', '')
            action_filter = request.query_params.get('action', '')

            queryset = Permission.objects.all()
            if resource:
                queryset = queryset.filter(resource=resource)
            if action_filter:
                queryset = queryset.filter(action=action_filter)

            perms = list(queryset.values('id', 'codename', 'name', 'resource', 'action', 'description'))
            return Response({'permissions': perms, 'count': len(perms)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            perm = Permission.objects.create(**request.data)
            return Response({'permission_id': perm.id, 'codename': perm.codename}, status=201)
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class PermissionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, permission_id):
        try:
            perm = Permission.objects.get(id=permission_id)
            roles_with_perm = list(
                RolePermission.objects.filter(permission=perm).values_list('role__name', flat=True)
            )
            return Response({
                'id': perm.id,
                'codename': perm.codename,
                'name': perm.name,
                'resource': perm.resource,
                'action': perm.action,
                'description': perm.description,
                'roles': roles_with_perm,
            })
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request, permission_id):
        try:
            perm = Permission.objects.get(id=permission_id)
            codename = perm.codename
            role_count = RolePermission.objects.filter(permission=perm).count()
            perm.delete()
            return Response({'deleted': codename, 'removed_from_roles': role_count})
        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class UserPermissionCheckView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            user_id = request.data.get('user_id')
            permission_codename = request.data.get('permission')
            resource = request.data.get('resource', '')

            query = f"""
                SELECT COUNT(*) FROM auth_role_permissions rp
                JOIN auth_permissions p ON rp.permission_id = p.id
                JOIN auth_users u ON u.role = (SELECT name FROM auth_roles WHERE id = rp.role_id)
                WHERE u.id = {user_id}
                AND p.codename = '{permission_codename}'
            """

            with connection.cursor() as cursor:
                cursor.execute(query)
                count = cursor.fetchone()[0]

            has_permission = count > 0
            return Response({
                'user_id': user_id,
                'permission': permission_codename,
                'has_permission': has_permission,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class PermissionGroupView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            grouped = {}
            permissions = Permission.objects.all().order_by('resource', 'action')

            for perm in permissions:
                resource = perm.resource
                if resource not in grouped:
                    grouped[resource] = []
                grouped[resource].append({
                    'id': perm.id,
                    'codename': perm.codename,
                    'name': perm.name,
                    'action': perm.action,
                })

            return Response({'groups': grouped, 'total_resources': len(grouped)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class EffectivePermissionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        try:
            user = User.objects.get(id=user_id)

            query = f"""
                SELECT DISTINCT p.id, p.codename, p.name, p.resource, p.action
                FROM auth_permissions p
                JOIN auth_role_permissions rp ON p.id = rp.permission_id
                JOIN auth_roles r ON rp.role_id = r.id
                JOIN auth_users u ON u.role = r.name
                WHERE u.id = {user_id}
                ORDER BY p.resource, p.action
            """

            with connection.cursor() as cursor:
                cursor.execute(query)
                columns = [col[0] for col in cursor.description]
                permissions = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response({
                'user_id': user_id,
                'username': user.username,
                'role': user.role,
                'effective_permissions': permissions,
                'count': len(permissions),
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def bulk_permission_sync(request):
    try:
        permissions_data = request.data.get('permissions', [])
        created = 0
        updated = 0

        for perm_data in permissions_data:
            codename = perm_data.get('codename')
            perm, is_new = Permission.objects.update_or_create(
                codename=codename,
                defaults={
                    'name': perm_data.get('name', codename),
                    'resource': perm_data.get('resource', ''),
                    'action': perm_data.get('action', ''),
                    'description': perm_data.get('description', ''),
                }
            )
            if is_new:
                created += 1
            else:
                updated += 1

        return Response({'created': created, 'updated': updated})

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)


class PermissionMatrixView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            roles = Role.objects.all()
            resources = Permission.objects.values_list('resource', flat=True).distinct()

            matrix = {}
            for role in roles:
                matrix[role.name] = {}
                for resource in resources:
                    perms = Permission.objects.filter(
                        resource=resource,
                        rolepermission__role=role,
                    ).values_list('action', flat=True)
                    matrix[role.name][resource] = list(perms)

            return Response({'matrix': matrix, 'roles': [r.name for r in roles], 'resources': list(resources)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def post(self, request):
        try:
            role_name = request.data.get('role')
            resource = request.data.get('resource')
            actions = request.data.get('actions', [])

            role = Role.objects.get(name=role_name)

            RolePermission.objects.filter(
                role=role,
                permission__resource=resource,
            ).delete()

            added = []
            for action in actions:
                perm, _ = Permission.objects.get_or_create(
                    resource=resource,
                    action=action,
                    defaults={'codename': f"{resource}:{action}", 'name': f"{resource} {action}"}
                )
                RolePermission.objects.get_or_create(role=role, permission=perm)
                added.append(f"{resource}:{action}")

            return Response({'role': role_name, 'resource': resource, 'granted': added})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)
