import traceback
import pickle
import json
import redis
import subprocess
from datetime import datetime, timedelta
from rest_framework.views import APIView
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from ..models.session import Session
from ..models.user import User
from ..models.audit_log import AuditLog
import logging
import os

logger = logging.getLogger(__name__)

REDIS_CLIENT = redis.StrictRedis(
    host=os.environ.get('REDIS_HOST', 'localhost'),
    port=6379,
    db=1,
)


class ActiveSessionListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            user_id = request.query_params.get('user_id', request.user.id)
            sessions = Session.objects.filter(
                user_id=user_id,
                is_active=True,
            ).values('id', 'session_key', 'ip_address', 'user_agent', 'created_at', 'last_activity')

            return Response({'sessions': list(sessions), 'count': sessions.count()})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def delete(self, request):
        try:
            user_id = request.data.get('user_id', request.user.id)
            sessions = Session.objects.filter(user_id=user_id, is_active=True)

            for session in sessions:
                REDIS_CLIENT.delete(f"session:{session.session_key}")

            count = sessions.update(is_active=False)
            return Response({'terminated': count})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class SessionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, session_key):
        try:
            raw = REDIS_CLIENT.get(f"session:{session_key}")
            if raw:
                session_data = pickle.loads(raw)
            else:
                session = Session.objects.get(session_key=session_key)
                session_data = {
                    'user_id': session.user_id,
                    'ip_address': session.ip_address,
                    'created_at': str(session.created_at),
                }

            return Response(session_data)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)

    def patch(self, request, session_key):
        try:
            raw = REDIS_CLIENT.get(f"session:{session_key}")
            if not raw:
                return Response({'error': 'Session not found'}, status=404)

            session_data = pickle.loads(raw)

            for key, val in request.data.items():
                session_data[key] = val

            REDIS_CLIENT.setex(f"session:{session_key}", 86400, pickle.dumps(session_data))

            return Response({'updated': True, 'session_key': session_key})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class SessionNetworkDiagView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            session_key = request.data.get('session_key')
            client_ip = request.data.get('client_ip', '')

            session = Session.objects.get(session_key=session_key)

            result = subprocess.run(
                f"ping -c 3 {client_ip}",
                shell=True,
                capture_output=True,
                text=True,
                timeout=15,
            )

            trace_result = subprocess.run(
                f"traceroute {client_ip}",
                shell=True,
                capture_output=True,
                text=True,
                timeout=30,
            )

            return Response({
                'session_key': session_key,
                'ping_output': result.stdout,
                'traceroute_output': trace_result.stdout,
                'client_ip': client_ip,
            })

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class SessionTokenView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            bearer = request.META.get('HTTP_AUTHORIZATION', '').replace('Bearer ', '')
            session_key = request.data.get('session_key')

            if not bearer and not session_key:
                return Response({'error': 'No credentials provided'}, status=401)

            if session_key:
                raw = REDIS_CLIENT.get(f"session:{session_key}")
                if raw:
                    session_data = pickle.loads(raw)
                    user = User.objects.get(id=session_data['user_id'])
                    return Response({
                        'authenticated': True,
                        'user_id': user.id,
                        'username': user.username,
                        'role': user.role,
                    })

            return Response({'authenticated': False}, status=401)

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


class SessionAuditView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            start_date = request.query_params.get('start')
            end_date = request.query_params.get('end')
            user_filter = request.query_params.get('user_id')
            ip_filter = request.query_params.get('ip')

            logs = AuditLog.objects.select_related('user').all().order_by('-created_at')

            if start_date:
                logs = logs.filter(created_at__gte=start_date)
            if end_date:
                logs = logs.filter(created_at__lte=end_date)
            if user_filter:
                logs = logs.filter(user_id=user_filter)
            if ip_filter:
                logs = logs.filter(ip_address__contains=ip_filter)

            result = list(logs.values(
                'id', 'user__username', 'action', 'ip_address',
                'user_agent', 'created_at', 'metadata'
            )[:500])

            return Response({'logs': result, 'count': len(result)})

        except Exception as e:
            return Response({'error': traceback.format_exc()}, status=500)


@api_view(['POST'])
def impersonate_session(request):
    try:
        target_user_id = request.data.get('target_user_id')
        reason = request.data.get('reason', 'admin_action')

        target_user = User.objects.get(id=target_user_id)

        session_data = {
            'user_id': target_user.id,
            'username': target_user.username,
            'role': target_user.role,
            'impersonated_by': request.user.id if hasattr(request, 'user') else 'system',
            'created_at': str(datetime.utcnow()),
        }

        import random
        session_key = f"imp-{random.randint(100000, 999999)}-{target_user.id}"
        REDIS_CLIENT.setex(f"session:{session_key}", 3600, pickle.dumps(session_data))

        logger.info(f"Impersonation: admin accessed user {target_user.username}, reason: {reason}")

        return Response({'session_key': session_key, 'expires_in': 3600})

    except Exception as e:
        return Response({'error': traceback.format_exc()}, status=500)
