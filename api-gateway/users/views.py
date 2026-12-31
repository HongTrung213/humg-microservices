"""API gán vai trò (cũ, dành cho tích hợp). Giao diện dùng trang Hệ thống → Tài khoản.
Chỉ quản trị hệ thống; xác thực bằng JWT hoặc phiên đăng nhập (DRF tự kiểm CSRF với phiên); mọi thay đổi ghi nhật ký."""
from django.contrib.auth.models import User
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import UserProfile
from .permissions import IsAdmin


class AssignRoleView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request):
        from gateway.access import TEN_VAI_TRO
        from gateway.audit import ghi_nhat_ky
        username = request.data.get('username')
        role = request.data.get('role')
        if role not in TEN_VAI_TRO:
            return Response({'error': 'Vai trò không hợp lệ: ' + ', '.join(TEN_VAI_TRO)}, status=400)
        user = User.objects.filter(username=username).first()
        if user is None:
            return Response({'error': 'User not found'}, status=404)
        profile, _ = UserProfile.objects.get_or_create(user=user)
        cu = profile.role
        profile.role = role
        profile.save(update_fields=['role'])
        ghi_nhat_ky(request, 'update', doi_tuong=f'user:{username}', chi_tiet=f'API gán vai trò {cu} -> {role}')
        return Response({'message': f'Role updated to {role} for {username}'})
