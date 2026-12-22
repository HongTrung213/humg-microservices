"""Ghi nhật ký thao tác (audit log) cho mọi thao tác ghi ở trang quản trị, xuất dữ liệu, đăng nhập."""
import logging

from django.urls import resolve, Resolver404

logger = logging.getLogger(__name__)

BO_QUA = ('/static/', '/media/', '/api/token/refresh/', '/favicon')
TU_KHOA = (('delete', 'delete'), ('import', 'import'), ('export', 'export'), ('xuat', 'export'),
           ('send', 'send'), ('gui', 'send'), ('verify', 'approve'), ('approve', 'approve'),
           ('edit', 'update'), ('add', 'create'), ('create', 'create'), ('password', 'password'))
AN_TRUONG = ('password', 'csrfmiddlewaretoken', 'token', 'secret', 'mat_khau')


def _ip(request):
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or None


def _hanh_dong(path, method, url_name):
    key = f'{url_name} {path}'.lower()
    for tu, hd in TU_KHOA:
        if tu in key:
            return hd
    return {'POST': 'create', 'PUT': 'update', 'PATCH': 'update', 'DELETE': 'delete'}.get(method, 'view')


def ghi_nhat_ky(request, hanh_dong, chi_tiet='', doi_tuong='', ma_trang_thai=None, user=None):
    try:
        from users.models import NhatKyHeThong
        from .access import vai_tro
        user = user or (request.user if getattr(request, 'user', None) and request.user.is_authenticated else None)
        try:
            ten_url = resolve(request.path_info).url_name or ''
        except Resolver404:
            ten_url = ''
        NhatKyHeThong.objects.create(
            user=user, username=getattr(user, 'username', '') or '', vai_tro=vai_tro(user) if user else '',
            hanh_dong=hanh_dong[:40], duong_dan=request.get_full_path()[:500], phuong_thuc=request.method,
            ten_url=ten_url[:100], doi_tuong=str(doi_tuong)[:200], chi_tiet=chi_tiet[:4000],
            ma_trang_thai=ma_trang_thai, ip=_ip(request))
    except Exception:  # noqa: BLE001 – nhật ký không được làm hỏng request
        logger.exception('Không ghi được nhật ký')


class AuditLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path_info
        if path.startswith(BO_QUA):
            return response
        method = request.method
        user = getattr(request, 'user', None)
        dang_nhap = getattr(user, 'is_authenticated', False)
        try:
            url_name = resolve(path).url_name or ''
        except Resolver404:
            url_name = ''
        is_export = method == 'GET' and (('export' in path or 'xuat' in path) or request.GET.get('export'))
        if method in ('POST', 'PUT', 'PATCH', 'DELETE') and dang_nhap and (
                path.startswith('/admin/') or path.startswith('/profile/') or url_name in (
                    'nop_chung_chi', 'quick_add_cert_portal', 'student_delete_cert', 'cap_nhat_ho_so',
                    'yeu_cau_ho_tro', 'yeu_cau_tao', 'dk_chon')):
            data = {k: (v if k.lower() not in AN_TRUONG and not any(a in k.lower() for a in AN_TRUONG) else '***')
                    for k, v in request.POST.items()}
            chi_tiet = ', '.join(f'{k}={str(v)[:80]}' for k, v in list(data.items())[:25])
            if request.FILES:
                chi_tiet += ' | tệp: ' + ', '.join(f.name for f in request.FILES.values())
            ghi_nhat_ky(request, _hanh_dong(path, method, url_name), chi_tiet,
                        doi_tuong=url_name, ma_trang_thai=response.status_code)
        elif is_export and dang_nhap and response.status_code == 200:
            ghi_nhat_ky(request, 'export', doi_tuong=url_name, ma_trang_thai=200)
        elif response.status_code == 403 and dang_nhap and path.startswith('/admin/'):
            ghi_nhat_ky(request, 'denied', doi_tuong=url_name, ma_trang_thai=403)
        return response
