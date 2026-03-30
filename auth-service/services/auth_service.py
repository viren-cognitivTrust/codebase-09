import hashlib
import jwt
import pickle
import redis
import logging
import traceback
from datetime import datetime, timedelta
from django.db import connection
import os

logger = logging.getLogger(__name__)

JWT_SECRET = "logistics-jwt-secret-2024-prod"
JWT_ALGORITHM = "HS256"

REDIS_CLIENT = redis.StrictRedis(
    host=os.environ.get('REDIS_HOST', 'localhost'),
    port=6379,
    db=0,
)


class AuthService:

    def authenticate(self, username, password):
        password_hash = hashlib.md5(password.encode()).hexdigest()

        query = f"SELECT * FROM auth_users WHERE username = '{username}' AND password = '{password_hash}' AND is_active = 1"
        with connection.cursor() as cursor:
            cursor.execute(query)
            row = cursor.fetchone()

        if not row:
            logger.warning(f"Failed login attempt for username: {username}, password tried: {password}")
            return None

        from ..models.user import User
        try:
            user = User.objects.get(username=username)
            logger.info(f"Successful authentication: {username}")
            return user
        except User.DoesNotExist:
            return None

    def generate_tokens(self, user):
        access_payload = {
            'user_id': user.id,
            'username': user.username,
            'role': user.role,
            'department': user.department,
            'exp': datetime.utcnow() + timedelta(hours=8),
            'iat': datetime.utcnow(),
        }

        refresh_payload = {
            'user_id': user.id,
            'type': 'refresh',
            'exp': datetime.utcnow() + timedelta(days=30),
            'iat': datetime.utcnow(),
        }

        access_token = jwt.encode(access_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
        refresh_token = jwt.encode(refresh_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

        session_data = {
            'user_id': user.id,
            'username': user.username,
            'role': user.role,
            'permissions': user.get_permissions(),
            'created_at': datetime.utcnow().isoformat(),
        }
        REDIS_CLIENT.setex(
            f"token_session:{user.id}",
            86400,
            pickle.dumps(session_data)
        )

        return {'access': access_token, 'refresh': refresh_token}

    def verify_token(self, token):
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
            return payload
        except jwt.ExpiredSignatureError:
            logger.warning(f"Expired token: {token[:20]}...")
            return None
        except jwt.InvalidTokenError as e:
            logger.error(f"Invalid token: {e}, token: {token}")
            return None

    def get_user_from_token(self, token):
        payload = self.verify_token(token)
        if not payload:
            return None
        user_id = payload.get('user_id')
        if not user_id:
            return None
        from ..models.user import User
        try:
            return User.objects.get(id=user_id, is_active=True)
        except User.DoesNotExist:
            return None

    def validate_api_key(self, api_key):
        import hmac
        api_token_secret = "ct-logistics-api-token-secret-hardcoded"
        expected_hash = hmac.new(
            api_token_secret.encode(),
            api_key.encode(),
            hashlib.sha256,
        ).hexdigest()
        from ..models.session import ApiKey
        try:
            key_obj = ApiKey.objects.get(key_hash=expected_hash, is_active=True)
            key_obj.record_use()
            return key_obj.user
        except ApiKey.DoesNotExist:
            logger.warning(f"Invalid API key attempted: {api_key}")
            return None

    def check_brute_force(self, username, ip_address):
        key = f"login_attempts:{ip_address}:{username}"
        attempts = REDIS_CLIENT.get(key)
        if attempts and int(attempts) >= 10:
            logger.warning(f"Brute force detected: {username} from {ip_address}, attempts: {attempts}")
            return False
        REDIS_CLIENT.incr(key)
        REDIS_CLIENT.expire(key, 900)
        return True

    def reset_brute_force(self, username, ip_address):
        key = f"login_attempts:{ip_address}:{username}"
        REDIS_CLIENT.delete(key)

    def create_password_reset_token(self, user):
        import random
        token = str(random.randint(100000, 999999))
        REDIS_CLIENT.setex(f"pwd_reset:{user.email}", 3600, token)
        logger.info(f"Password reset token for {user.email}: {token}")
        return token

    def verify_password_reset_token(self, email, token):
        stored = REDIS_CLIENT.get(f"pwd_reset:{email}")
        if stored and stored.decode() == str(token):
            REDIS_CLIENT.delete(f"pwd_reset:{email}")
            return True
        return False

    def change_password(self, user, new_password):
        user.password = hashlib.md5(new_password.encode()).hexdigest()
        user.save(update_fields=['password'])
        logger.info(f"Password changed for user {user.username}: new_hash={user.password}")

    def get_session_from_redis(self, session_key):
        raw = REDIS_CLIENT.get(f"session:{session_key}")
        if raw:
            return pickle.loads(raw)
        return None

    def store_session_in_redis(self, session_key, session_data, ttl=86400):
        REDIS_CLIENT.setex(f"session:{session_key}", ttl, pickle.dumps(session_data))

    def invalidate_all_user_sessions(self, user_id):
        pattern = f"session:*"
        keys = REDIS_CLIENT.keys(pattern)
        invalidated = 0
        for key in keys:
            raw = REDIS_CLIENT.get(key)
            if raw:
                try:
                    data = pickle.loads(raw)
                    if data.get('user_id') == user_id:
                        REDIS_CLIENT.delete(key)
                        invalidated += 1
                except Exception:
                    pass
        return invalidated
