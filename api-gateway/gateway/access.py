"""
Phân quyền giao diện quản trị theo vai trò (RBAC) – theo thuyết minh đề tài.

Vai trò (UserProfile.role):
  admin    Quản trị hệ thống: toàn quyền, quản lý tài khoản, nhật ký
  staff    Cán bộ CFI HUMG: vận hành (sinh viên, đợt thi, điểm, chứng chỉ, lớp, CMS, cảnh báo)
  teacher  Cố vấn học tập / giảng viên: xem SV các lớp phụ trách, ghi ý kiến tư vấn
  khoa     Cán bộ khoa: xem, báo cáo SV của khoa, ghi ý kiến tư vấn
  phong_dt Phòng Đào tạo: xem, báo cáo toàn trường, rà soát điều kiện tốt nghiệp
  ctsv     Phòng CTCT-SV: xem, báo cáo toàn trường, theo dõi cảnh báo
  student  Sinh viên: chỉ cổng sinh viên
Phạm vi dữ liệu (khoa / lớp) được gắn vào JWT và các service tự lọc.
"""
from functools import wraps
from urllib.parse import quote

from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

QUAN_TRI = ('admin', 'staff')                                   # vận hành, ghi dữ liệu
CAN_BO = ('admin', 'staff', 'teacher', 'khoa', 'phong_dt', 'ctsv')  # vào được trang quản trị
TU_VAN = ('admin', 'staff', 'teacher', 'khoa', 'phong_dt', 'ctsv')  # ghi ý kiến tư vấn
XET_CDR = ('admin', 'staff')        # Trung tâm lập + chốt danh sách CĐR gửi Phòng ĐT (Phòng ĐT quyết định giao ĐA/KL, tốt nghiệp)
MO_KHOA_XET = ('admin',)            # mở khóa danh sách đã gửi (bắt buộc lý do + người duyệt)
TEN_VAI_TRO = {
    'admin': 'Quản trị hệ thống', 'staff': 'Cán bộ Trung tâm', 'teacher': 'Cố vấn học tập',
    'khoa': 'Cán bộ khoa', 'phong_dt': 'Phòng Đào tạo', 'ctsv': 'Phòng CTCT-SV', 'student': 'Sinh viên',
}


def vai_tro(user):
    if not (user and user.is_authenticated):
        return ''
    if user.is_superuser:
        return 'admin'
    profile = getattr(user, 'profile', None)
    return getattr(profile, 'role', '') or 'student'


def _guard(roles, message):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"{reverse('students:dang_nhap')}?next={quote(request.get_full_path())}")
            if vai_tro(request.user) not in roles:
                raise PermissionDenied(message)
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


superadmin_required = _guard(('admin',), 'Chỉ quản trị hệ thống được truy cập')
admin_required = _guard(QUAN_TRI, 'Chỉ cán bộ Trung tâm được thực hiện chức năng này')
backoffice_required = _guard(CAN_BO, 'Chỉ cán bộ được truy cập trang quản trị')
teacher_required = backoffice_required


def _url_portal(name):
    from django.urls import NoReverseMatch, reverse
    try:
        return reverse(name)
    except NoReverseMatch:
        return '#'


def _url_tra_cuu():
    return _url_portal('students:tra_cuu')


def context(request):
    """Context processor: biến vai trò cho template (ẩn/hiện menu, nút)."""
    role = vai_tro(getattr(request, 'user', None))
    profile = getattr(getattr(request, 'user', None), 'profile', None) if role else None
    from django.conf import settings
    return {
        'ten_trung_tam': settings.TEN_TRUNG_TAM,
        'ten_tieng_anh': settings.TEN_TIENG_ANH,
        'ten_viet_tat': settings.TEN_VIET_TAT,
        'tt_dia_chi': getattr(settings, 'TT_DIA_CHI', ''),
        'tt_van_phong': getattr(settings, 'TT_VAN_PHONG', ''),
        'tt_dien_thoai': getattr(settings, 'TT_DIEN_THOAI', ''),
        'tt_dien_thoai_so': ''.join(c for c in getattr(settings, 'TT_DIEN_THOAI', '') if c.isdigit()),
        'tt_email': getattr(settings, 'TT_EMAIL', ''),
        'kqt_url': getattr(settings, 'KQT_URL', ''),
        'nop_cc_online': getattr(settings, 'SV_NOP_CHUNG_CHI_ONLINE', False),
        # Sinh viên / khách tra cứu kết quả trên kqt; cán bộ dùng trang tra cứu nội bộ (tra được mọi MSSV)
        'tra_cuu_ngoai': bool(getattr(settings, 'KQT_URL', '')) and role not in CAN_BO,
        'tra_cuu_url': (getattr(settings, 'KQT_URL', '') if getattr(settings, 'KQT_URL', '') and role not in CAN_BO
                        else _url_tra_cuu()),
        # Lịch thi, đợt thi do kqt quản lý: sinh viên / khách bấm "Lịch thi" mở trang kqt
        'lich_thi_url': (getattr(settings, 'KQT_URL', '') if getattr(settings, 'KQT_URL', '') and role not in CAN_BO
                         else _url_portal('students:lich_thi')),
        'vai_tro': role,
        'ten_vai_tro': TEN_VAI_TRO.get(role, ''),
        'la_quan_tri': role in QUAN_TRI,
        'la_admin': role == 'admin',
        'la_can_bo': role in CAN_BO,
        'co_quyen_xet_cdr': role in XET_CDR,
        'co_quyen_mo_khoa': role in MO_KHOA_XET,
        'pham_vi_label': (f"Khoa: {getattr(profile, 'ten_khoa', '') or getattr(profile, 'khoa_id', '')}" if role == 'khoa'
                          else f"Lớp: {getattr(profile, 'lop_phu_trach', '')}" if role == 'teacher' else ''),
    }
