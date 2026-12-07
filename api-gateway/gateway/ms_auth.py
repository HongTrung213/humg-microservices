"""
Đăng nhập bằng tài khoản Microsoft 365 của trường.

Cấu hình qua biến môi trường (Azure Portal → App registrations):
  MS_CLIENT_ID, MS_CLIENT_SECRET   : Application (client) ID và client secret
  MS_TENANT_ID                     : Directory (tenant) ID của HUMG – chỉ tài khoản trong tenant này đăng nhập được
  MS_STUDENT_DOMAIN                : mặc định student.humg.edu.vn
  MS_STAFF_DOMAINS                 : mặc định humg.edu.vn (nhiều domain cách nhau dấu phẩy)
  Redirect URI cần khai báo trong Azure: https://<tên miền>/oauth/complete/microsoft-graph/

Quy tắc:
  - Email sinh viên <MSSV>@student.humg.edu.vn -> tài khoản username = MSSV (tạo nếu chưa có), gắn hồ sơ SV;
    nếu Student Service chưa có hồ sơ thì tạo hồ sơ tối thiểu, đánh dấu "chưa xác minh" để Trung tâm bổ sung.
  - Email cán bộ: CHỈ đăng nhập được khi quản trị đã cấp tài khoản trước với đúng email đó (vai trò do quản trị gán).
  - Domain khác: từ chối.
"""
import os
import re

import requests
from django.contrib.auth.models import User
from social_core.backends.microsoft import MicrosoftOAuth2
try:                                   # social-auth-core >= 7
    from social_core.exceptions import AuthPolicyError as AuthForbidden
except ImportError:                    # bản cũ
    from social_core.exceptions import AuthForbidden

# BẮT BUỘC tenant của trường: để trống (hoặc organizations/common) thì mọi tổ chức dùng Microsoft đều đăng nhập được,
# kết hợp thuộc tính mail do quản trị tổ chức khác tự đặt -> giả danh SV / cán bộ (lỗ hổng "nOAuth"). Khi đó tắt đăng nhập M365.
_TENANT_RAW = os.getenv('MS_TENANT_ID', '').strip()
TENANT = _TENANT_RAW if _TENANT_RAW.lower() not in ('', 'organizations', 'common', 'consumers') else ''
STUDENT_DOMAIN = os.getenv('MS_STUDENT_DOMAIN', 'student.humg.edu.vn').lower()
STAFF_DOMAINS = [d.strip().lower() for d in os.getenv('MS_STAFF_DOMAINS', 'humg.edu.vn').split(',') if d.strip()]


class HumgMicrosoftOAuth2(MicrosoftOAuth2):
    """Microsoft Graph giới hạn theo tenant của trường (không dùng endpoint /common)."""
    name = 'microsoft-graph'
    AUTHORIZATION_URL = f'https://login.microsoftonline.com/{TENANT or "invalid-tenant"}/oauth2/v2.0/authorize'
    ACCESS_TOKEN_URL = f'https://login.microsoftonline.com/{TENANT or "invalid-tenant"}/oauth2/v2.0/token'

    def get_user_details(self, response):
        details = super().get_user_details(response)
        details['email'] = _email(details, response)      # dùng UPN cho cả bước kiểm tra domain của social-auth
        return details

    def user_data(self, access_token, *args, **kwargs):
        return self.get_json(
            'https://graph.microsoft.com/v1.0/me',
            params={'$select': 'id,displayName,givenName,surname,mail,userPrincipalName,mobilePhone,'
                               'jobTitle,department,officeLocation,employeeId'},
            headers={'Accept': 'application/json', 'Authorization': f'Bearer {access_token}'},
        )


def ms_configured():
    return bool(os.getenv('MS_CLIENT_ID') and os.getenv('MS_CLIENT_SECRET') and TENANT)


def _email(details, response):
    """Định danh = userPrincipalName (tên đăng nhập M365, luôn thuộc domain đã xác minh của tenant).
    KHÔNG dùng thuộc tính mail / claim email: có thể bị đặt tuỳ ý, không được Microsoft xác minh."""
    upn = (response.get('userPrincipalName') or '').strip().lower()
    if '#ext#' in upn:                     # tài khoản khách (B2B) mời từ tổ chức khác
        return ''
    return upn


def mssv_tu_email(email, response=None):
    """MSSV 10 chữ số lấy từ phần trước @ của email sinh viên, hoặc employeeId trên Microsoft 365."""
    m = re.search(r'\d{10}', email.split('@', 1)[0])
    if m:
        return m.group(0)
    emp = str((response or {}).get('employeeId') or '')
    return emp if re.fullmatch(r'\d{10}', emp) else ''


def phan_loai_tai_khoan(backend, details, response, user=None, *args, **kwargs):
    """Bước pipeline: xác định SV / cán bộ, chặn tài khoản không hợp lệ."""
    if not TENANT:
        raise AuthForbidden(backend, 'Đăng nhập Microsoft 365 chưa được cấu hình (thiếu MS_TENANT_ID).')
    email = _email(details, response)
    domain = email.rsplit('@', 1)[-1] if '@' in email else ''
    if domain == STUDENT_DOMAIN:
        mssv = mssv_tu_email(email, response)
        if not mssv:
            raise AuthForbidden(backend, 'Không xác định được MSSV từ email sinh viên.')
        details['username'] = mssv
        out = {'la_sinh_vien': True, 'ma_sv': mssv, 'username': mssv}
        if user is None:
            existing = User.objects.filter(username=mssv).first()
            if existing:
                from .access import vai_tro
                if not existing.is_active or vai_tro(existing) != 'student':
                    raise AuthForbidden(backend, 'Tài khoản này không phải tài khoản sinh viên. Liên hệ quản trị.')
                out['user'] = existing
        return out
    if domain in STAFF_DOMAINS:
        if user is not None:
            return {'la_sinh_vien': False}
        existing = User.objects.filter(email__iexact=email, is_active=True).first()
        if not existing:
            raise AuthForbidden(backend, 'Tài khoản cán bộ chưa được cấp quyền trên hệ thống. Liên hệ quản trị.')
        return {'user': existing, 'la_sinh_vien': False}
    raise AuthForbidden(backend, 'Chỉ chấp nhận tài khoản Microsoft 365 của Trường Đại học Mỏ - Địa chất.')


def dong_bo_ho_so(strategy, backend, user=None, response=None, details=None, la_sinh_vien=False, ma_sv='', is_new=False,
                  *args, **kwargs):
    """Bước cuối: gắn vai trò, đồng bộ hồ sơ SV từ Microsoft 365 sang Student Service, ghi nhật ký."""
    if user is None:
        return
    from users.models import UserProfile
    from .views import STUDENT_SERVICE, _svc_headers
    from .audit import ghi_nhat_ky

    try:
        profile = user.profile          # cùng instance với signal post_save(User) -> không bị ghi đè
    except UserProfile.DoesNotExist:
        profile = UserProfile.objects.create(user=user)
    profile.dang_nhap_microsoft = True
    response = response or {}
    if la_sinh_vien:
        if not profile.role or (is_new and profile.role != 'student'):
            profile.role = 'student'
        profile.ma_sv = ma_sv
        if not user.email:
            User.objects.filter(pk=user.pk).update(email=_email(details or {}, response))
        try:
            r = requests.get(STUDENT_SERVICE + 'sinhvien/', params={'ma_sv': ma_sv}, headers=_svc_headers(), timeout=8)
            ds = r.json() if r.status_code == 200 else []
            ho_ten = response.get('displayName') or ''
            if not ds:
                requests.post(STUDENT_SERVICE + 'ensure-students/', headers=_svc_headers(), timeout=8,
                              json={'students': [{'ma_sv': ma_sv, 'ho_ten': ho_ten}]})
                r = requests.get(STUDENT_SERVICE + 'sinhvien/', params={'ma_sv': ma_sv}, headers=_svc_headers(), timeout=8)
                ds = r.json() if r.status_code == 200 else []
                if ds:
                    requests.patch(f"{STUDENT_SERVICE}sinhvien/{ds[0]['id']}/", headers=_svc_headers(), timeout=8,
                                   json={'xac_minh': False})
            elif ds:
                sv, patch = ds[0], {}
                if not sv.get('email_truong'):
                    patch['email_truong'] = _email(details or {}, response)
                if ho_ten and (not sv.get('ho_ten') or str(sv.get('ho_ten')).startswith('SV_')):
                    patch['ho_ten'] = ho_ten
                if response.get('mobilePhone') and not sv.get('so_dien_thoai'):
                    patch['so_dien_thoai'] = str(response['mobilePhone'])[:15]
                if patch:
                    requests.patch(f"{STUDENT_SERVICE}sinhvien/{sv['id']}/", headers=_svc_headers(), timeout=8, json=patch)
        except requests.RequestException:
            pass
    profile.save()
    request = getattr(strategy, 'request', None)
    if request is not None:
        ghi_nhat_ky(request, 'login', chi_tiet='Microsoft 365' + (' (tài khoản mới)' if is_new else ''), user=user)
