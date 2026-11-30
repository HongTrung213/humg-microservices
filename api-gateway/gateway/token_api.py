"""API cấp token (/api/token/) có kèm vai trò + phạm vi để các service phân quyền.
Áp dụng cùng giới hạn đăng nhập sai như trang đăng nhập (gateway/security.py)."""
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from .audit import ghi_nhat_ky
from .security import PHUT_KHOA, bi_khoa, ip_cua


class HumgTokenSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        from .views import _mint_user_token
        return _mint_user_token(user)

    def validate(self, attrs):
        request = self.context.get('request')
        username = attrs.get(self.username_field, '')
        if request is not None and bi_khoa(username, ip_cua(request)):
            ghi_nhat_ky(request, 'login_locked', chi_tiet=f'username={username}')
            raise Throttled(detail=f'Đăng nhập sai quá nhiều lần, thử lại sau {PHUT_KHOA} phút.')
        try:
            return super().validate(attrs)
        except AuthenticationFailed:
            if request is not None:
                ghi_nhat_ky(request, 'login_failed', chi_tiet=f'username={username}')
            raise


class HumgTokenView(TokenObtainPairView):
    serializer_class = HumgTokenSerializer
