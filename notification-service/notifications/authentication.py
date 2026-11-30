"""
Xác thực + phân quyền DÙNG CHUNG cho các service (bản sao giống nhau ở mỗi service).

- Token JWT do Gateway (hoặc service khác) ký bằng khoá chung JWT_SIGNING_KEY.
- Claim "role" quyết định quyền:
    * service  : lời gọi nội bộ giữa các service / từ Gateway thay mặt sinh viên, khách
    * admin, staff                         : đọc + ghi
    * teacher (CVHT), khoa, phong_dt, ctsv : chỉ đọc (view có thể mở thêm quyền ghi qua `write_roles`)
    * token không có role hoặc role student: bị từ chối -> sinh viên chỉ truy cập qua Gateway
- Không có token: chỉ được GET các đường dẫn công khai khai báo trong settings.PUBLIC_READ_PATTERNS.
"""
import re
import time

from django.conf import settings
from rest_framework import permissions
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

STAFF_ROLES = {'admin', 'staff', 'teacher', 'khoa', 'phong_dt', 'ctsv'}
WRITE_ROLES = {'admin', 'staff', 'service'}


class TokenUser:
    """Người dùng dựng từ token (service không có bảng user riêng)."""

    def __init__(self, token):
        uid = token.get('user_id')
        self.id = self.pk = uid
        self.role = token.get('role') or ''
        self.username = token.get('username') or f'user_{uid}'
        self.email = ''
        self.first_name = self.last_name = ''
        self.khoa_id = token.get('khoa_id')
        self.lops = token.get('lops') or []
        self.is_authenticated = True
        self.is_anonymous = False
        self.is_active = True
        self.is_service = self.role == 'service'
        self.is_staff = self.role in STAFF_ROLES or self.is_service
        self.is_superuser = self.role == 'admin'

    def __str__(self):
        return f'TokenUser({self.id}, {self.role or "-"})'

    def get_full_name(self):
        return self.username

    def get_short_name(self):
        return self.username


# Giữ tên cũ để không phải sửa nơi khác
DummyUser = TokenUser


class CustomJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        if validated_token.get('user_id') is None:
            raise AuthenticationFailed('User ID not found in token')
        return TokenUser(validated_token)


class HumgAccessPolicy(permissions.BasePermission):
    message = 'Không có quyền truy cập dịch vụ này.'

    def has_permission(self, request, view):
        safe = request.method in permissions.SAFE_METHODS
        if safe and any(re.match(p, request.path) for p in getattr(settings, 'PUBLIC_READ_PATTERNS', ())):
            return True
        role = getattr(getattr(request, 'user', None), 'role', '') or ''
        if not role:
            return False
        if safe:
            return role in STAFF_ROLES or role == 'service'
        return role in (WRITE_ROLES | set(getattr(view, 'write_roles', ())))


def allow_write(*roles):
    """Permission cho function view: mở thêm quyền ghi cho các vai trò chỉ đọc (vd. teacher ghi chú tư vấn)."""
    extra = set(roles)

    class _Policy(HumgAccessPolicy):
        def has_permission(self, request, view):
            if request.method not in permissions.SAFE_METHODS:
                role = getattr(getattr(request, 'user', None), 'role', '') or ''
                if role in extra:
                    return True
            return super().has_permission(request, view)
    return _Policy


def pham_vi(user):
    """Phạm vi dữ liệu theo vai trò: {'khoa_id': x} cho cán bộ khoa, {'lops': [...]} cho CVHT, {} = toàn trường."""
    role = getattr(user, 'role', '') or ''
    if role == 'khoa':
        return {'khoa_id': getattr(user, 'khoa_id', None) or -1}
    if role == 'teacher':
        return {'lops': list(getattr(user, 'lops', None) or [])}
    return {}


_SERVICE_TOKEN = {'token': None, 'exp': 0}


def service_token():
    """Token nội bộ (role=service) cho lời gọi service -> service. Tự làm mới trước khi hết hạn."""
    if not _SERVICE_TOKEN['token'] or _SERVICE_TOKEN['exp'] - 120 < time.time():
        from rest_framework_simplejwt.tokens import AccessToken
        token = AccessToken()
        token['user_id'] = 0
        token['role'] = 'service'
        _SERVICE_TOKEN.update(token=str(token), exp=int(token['exp']))
    return _SERVICE_TOKEN['token']


def service_headers(extra=None):
    headers = {'Authorization': f'Bearer {service_token()}'}
    if extra:
        headers.update(extra)
    return headers
