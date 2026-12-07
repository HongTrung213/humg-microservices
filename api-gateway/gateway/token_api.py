"""API cấp token (/api/token/) có kèm vai trò + phạm vi để các service phân quyền.
Áp dụng cùng giới hạn đăng nhập sai như trang đăng nhập (gateway/security.py)."""
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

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
            data = super().validate(attrs)
        except AuthenticationFailed:
            if request is not None:
                ghi_nhat_ky(request, 'login_failed', chi_tiet=f'username={username}')
            raise
        from .security import dat_co_doi_mat_khau, mat_khau_yeu, phai_doi_mat_khau
        if mat_khau_yeu(attrs.get('password', ''), self.user):
            dat_co_doi_mat_khau(self.user, True)
        if phai_doi_mat_khau(self.user):
            raise AuthenticationFailed('Phải đổi mật khẩu trên web trước khi dùng API.')
        return data


class HumgTokenView(TokenObtainPairView):
    serializer_class = HumgTokenSerializer


class HumgTokenRefreshSerializer(TokenRefreshSerializer):
    """Làm mới token: kiểm tra lại tài khoản (còn hoạt động, chưa bị bắt đổi mật khẩu) và lấy vai trò / phạm vi MỚI
    từ cơ sở dữ liệu – không chép vai trò cũ trong refresh token (đã hạ quyền thì token mới cũng hạ theo)."""

    def validate(self, attrs):
        from django.contrib.auth.models import User
        from .security import phai_doi_mat_khau
        from .views import _mint_user_token
        refresh = RefreshToken(attrs['refresh'])
        user = User.objects.filter(pk=refresh.get('user_id')).first()
        if user is None or not user.is_active:
            raise AuthenticationFailed('Tài khoản không còn hoạt động.')
        if phai_doi_mat_khau(user):
            raise AuthenticationFailed('Phải đổi mật khẩu trên web trước khi dùng API.')
        return {'access': str(_mint_user_token(user).access_token)}


class HumgTokenRefreshView(TokenRefreshView):
    serializer_class = HumgTokenRefreshSerializer
