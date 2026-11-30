"""
Bảo mật đăng nhập của Gateway.

- Quy tắc mật khẩu (HumgPasswordValidator, cùng các validator mặc định của Django trong settings).
- Bắt đổi mật khẩu: tài khoản đăng nhập bằng mật khẩu yếu / mật khẩu tạm do quản trị cấp phải đổi trước khi
  dùng bất kỳ trang nào khác (BatDoiMatKhauMiddleware).
- Tạm khoá đăng nhập khi nhập sai nhiều lần (đếm trong nhật ký hệ thống nên đúng cả khi chạy nhiều tiến trình).
"""
import secrets
import string
from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from urllib.parse import quote

SO_LAN_SAI_TOI_DA = 5          # theo tài khoản
SO_LAN_SAI_THEO_IP = 20        # theo địa chỉ IP (dò nhiều tài khoản)
PHUT_KHOA = 15
MAT_KHAU_CU_MAC_DINH = {'humg@123456', '123456', '12345678', 'admin', 'password'}


class HumgPasswordValidator:
    """Mật khẩu phải có chữ và số, không phải mật khẩu mặc định cũ, không chứa tên đăng nhập / MSSV."""

    def validate(self, password, user=None):
        loi = []
        if password.lower() in MAT_KHAU_CU_MAC_DINH:
            loi.append('Không được dùng mật khẩu mặc định.')
        if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
            loi.append('Mật khẩu phải có cả chữ và số.')
        username = (getattr(user, 'username', '') or '').lower()
        if username and len(username) >= 4 and username in password.lower():
            loi.append('Mật khẩu không được chứa tên đăng nhập / MSSV.')
        if loi:
            raise ValidationError(loi, code='humg_password')

    def get_help_text(self):
        return 'Tối thiểu 8 ký tự, có cả chữ và số, không chứa tên đăng nhập / MSSV.'


def mat_khau_yeu(password, user=None):
    try:
        validate_password(password, user)
        return False
    except ValidationError:
        return True


def tao_mat_khau_tam(do_dai=10):
    """Mật khẩu tạm ngẫu nhiên, dễ đọc (bỏ các ký tự dễ nhầm 0/O, 1/l/I)."""
    chu = ''.join(c for c in string.ascii_letters if c not in 'OIl')
    so = '23456789'
    while True:
        mk = ''.join(secrets.choice(chu + so) for _ in range(do_dai - 1)) + secrets.choice('@#$%')
        if any(c.isupper() for c in mk) and any(c.islower() for c in mk) and any(c.isdigit() for c in mk):
            return mk


def _profile(user):
    from users.models import UserProfile
    profile = getattr(user, 'profile', None)
    if profile is None:
        profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def dat_co_doi_mat_khau(user, gia_tri=True):
    profile = _profile(user)
    if profile.phai_doi_mat_khau != gia_tri:
        profile.phai_doi_mat_khau = gia_tri
        profile.save(update_fields=['phai_doi_mat_khau'])


def phai_doi_mat_khau(user):
    if not (user and user.is_authenticated) or not user.has_usable_password():
        return False                                    # tài khoản Microsoft 365 không có mật khẩu
    return bool(getattr(_profile(user), 'phai_doi_mat_khau', False))


def ip_cua(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')) or None


def bi_khoa(username, ip=None):
    """True nếu tài khoản (hoặc IP) đã nhập sai quá số lần cho phép trong PHUT_KHOA phút gần nhất."""
    from users.models import NhatKyHeThong
    tu = timezone.now() - timedelta(minutes=PHUT_KHOA)
    qs = NhatKyHeThong.objects.filter(hanh_dong='login_failed', thoi_gian__gte=tu)
    if username and qs.filter(chi_tiet=f'username={username}').count() >= SO_LAN_SAI_TOI_DA:
        return True
    return bool(ip) and qs.filter(ip=ip).count() >= SO_LAN_SAI_THEO_IP


class BatDoiMatKhauMiddleware:
    """Tài khoản bị đánh dấu phải đổi mật khẩu chỉ được vào trang đổi mật khẩu và đăng xuất."""
    CHO_PHEP = ('/doi-mat-khau/', '/dang-xuat/', '/static/', '/media/', '/favicon')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and not request.path.startswith(self.CHO_PHEP) \
                and phai_doi_mat_khau(user):
            return redirect(f"{reverse('doi_mat_khau')}?next={quote(request.get_full_path())}")
        return self.get_response(request)


INLINE_AN_TOAN = ('image/jpeg', 'image/png', 'image/webp', 'application/pdf')


def tra_file_an_toan(resp, inline_ok=True):
    """Chuyển tiếp file do người dùng tải lên: chỉ hiển thị trực tiếp ảnh / PDF, mọi loại khác buộc tải về
    (không để trình duyệt chạy HTML / SVG / script trên tên miền của hệ thống)."""
    from django.http import Http404, HttpResponse
    import re
    if resp is None or resp.status_code != 200:
        raise Http404
    ctype = (resp.headers.get('Content-Type') or '').split(';')[0].strip().lower()
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', resp.headers.get('Content-Disposition', ''))
    ten = re.sub(r'[^\w.\-]', '_', m.group(1)) if m else 'tep'
    inline = inline_ok and ctype in INLINE_AN_TOAN
    out = HttpResponse(resp.content, content_type=ctype if inline else 'application/octet-stream')
    out['Content-Disposition'] = f'{"inline" if inline else "attachment"}; filename="{ten}"'
    out['X-Content-Type-Options'] = 'nosniff'
    return out


def url_an_toan(request, url, mac_dinh):
    """Chỉ chuyển hướng tới đường dẫn trong chính hệ thống (chặn open redirect kiểu //evil.com, /\\evil.com)."""
    from django.utils.http import url_has_allowed_host_and_scheme
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return mac_dinh
