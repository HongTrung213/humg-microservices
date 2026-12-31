# -*- coding: utf-8 -*-
import os
import requests
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth import logout, login as auth_login
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.conf import settings
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from datetime import datetime
import base64
from django.contrib.auth import authenticate, login
from django.http import Http404
from django.contrib.auth import update_session_auth_hash
from django.views.decorators.http import require_GET, require_POST

from functools import wraps
from django.core.exceptions import PermissionDenied
import time as _time
from urllib.parse import quote
from django.urls import reverse


# ================================================================
# PHIÊN ĐĂNG NHẬP ↔ JWT GỌI CÁC SERVICE
# Phiên Django kéo dài nhiều ngày nhưng access token chỉ sống 60 phút. Token hết hạn bị các
# service từ chối (401) kể cả ở API công khai -> trang admin trống trong khi trang public
# (gọi không kèm token) vẫn có dữ liệu. Luôn lấy token qua get_access_token().
# ================================================================
def _jwt_exp(token):
    return int(_jwt_payload(token).get('exp') or 0) if token else 0


STAFF_ROLES = ('admin', 'staff', 'teacher', 'khoa', 'phong_dt', 'ctsv')
_SERVICE_TOKEN = {'token': None, 'exp': 0}


def _jwt_payload(token):
    try:
        payload = token.split('.')[1]
        payload += '=' * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


def user_role(user):
    """Vai trò của user Django: superuser coi như admin; không có profile = sinh viên."""
    if not (user and user.is_authenticated):
        return ''
    if user.is_superuser:
        return 'admin'
    profile = getattr(user, 'profile', None)
    return getattr(profile, 'role', '') or 'student'


def service_token():
    """Token nội bộ (role=service): Gateway gọi service thay mặt sinh viên / khách.
    Gateway tự kiểm soát sinh viên chỉ thấy dữ liệu của mình."""
    if not _SERVICE_TOKEN['token'] or _SERVICE_TOKEN['exp'] - 120 < _time.time():
        from rest_framework_simplejwt.tokens import AccessToken
        token = AccessToken()
        token['user_id'] = 0
        token['role'] = 'service'
        _SERVICE_TOKEN.update(token=str(token), exp=int(token['exp']))
    return _SERVICE_TOKEN['token']


def _svc_headers():
    return {'Authorization': f'Bearer {service_token()}'}


def _mint_user_token(user):
    from rest_framework_simplejwt.tokens import RefreshToken
    refresh = RefreshToken.for_user(user)
    profile = getattr(user, 'profile', None)
    refresh['role'] = user_role(user)
    refresh['username'] = user.username
    if profile is not None:
        if getattr(profile, 'khoa_id', None):
            refresh['khoa_id'] = profile.khoa_id
        lops = getattr(profile, 'lop_phu_trach', '') or ''
        if lops:
            refresh['lops'] = [x.strip() for x in lops.split(',') if x.strip()]
    return refresh


def get_access_token(request, force_new=False):
    """Token gọi các service cho request hiện tại.
    - Cán bộ (admin, staff, CVHT, khoa, phòng ban): token riêng có claim role, tự cấp lại khi sắp hết hạn.
    - Sinh viên / khách: token dịch vụ (service tự từ chối token sinh viên)."""
    user = getattr(request, 'user', None)
    if user_role(user) not in STAFF_ROLES:
        return service_token()
    session = getattr(request, 'session', None)
    if session is None:
        return None
    token = session.get('access_token')
    claims = _jwt_payload(token) if token else {}
    if (not force_new and token and int(claims.get('exp') or 0) - 60 > _time.time()
            and claims.get('role') == user_role(user)):
        return token
    refresh = _mint_user_token(user)
    session['access_token'] = str(refresh.access_token)
    session['refresh_token'] = str(refresh)
    session['token_obtained_at'] = datetime.now().isoformat()
    return session['access_token']


# ---------- ĐỢT THI: mỗi đợt một môn ----------
LOAI_DOT_DAY_DU = {
    'CDR_TH': 'Chuẩn đầu ra Công nghệ thông tin',
    'CDR_NN': 'Chuẩn đầu ra Ngoại ngữ',
    'TDNN': 'Trình độ ngoại ngữ',
    'TIN_CHI': 'Trình độ ngoại ngữ',      # mã cũ
    'TATC': 'Kết quả học Tiếng Anh tăng cường (TATC)',
}
LOAI_DOT_NGAN = {'CDR_TH': 'CĐR CNTT', 'CDR_NN': 'CĐR Ngoại ngữ', 'TDNN': 'TĐNN', 'TIN_CHI': 'TĐNN', 'TATC': 'TATC'}
MON_THEO_LOAI = {'CDR_TH': 'CDR_TIN_HOC', 'CDR_NN': 'CDR_NGOAI_NGU', 'TDNN': 'TA_DAU_VAO', 'TIN_CHI': 'TA_DAU_VAO', 'TATC': 'TATC'}
TEN_MON = {'TA_DAU_VAO': 'Trình độ ngoại ngữ (TĐNN)', 'CDR_NGOAI_NGU': 'CĐR Ngoại ngữ', 'CDR_TIN_HOC': 'CĐR CNTT',
           'TATC': 'Tiếng Anh tăng cường (TATC)'}
IMPORT_THEO_LOAI = {     # (lịch thi, điểm) -> khoá IMPORT_EXAM_CONFIG
    'CDR_TH': ('lich_thi_cntt', 'diem_cntt'),
    'CDR_NN': ('lich_thi_nn', 'diem_cdr_nn'),
    'TDNN': ('lich_thi_tdnn', 'diem_tdnn'),
    'TIN_CHI': ('lich_thi_tdnn', 'diem_tdnn'),
    'TATC': (None, 'diem_tatc'),          # TATC: chỉ có file kết quả học, không có lịch thi
}
MA_LOAI_DOT = {'CDR_TH': 'CNTT', 'CDR_NN': 'CDRNN', 'TDNN': 'TDNN', 'TATC': 'TATC'}
LOAI_DOT_TAO = ('CDR_TH', 'CDR_NN', 'TDNN', 'TATC')
SO_LA_MA = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII']


def _nam_hoc_hien_tai(d=None):
    d = d or datetime.now().date()
    return f'{d.year}-{d.year + 1}' if d.month >= 8 else f'{d.year - 1}-{d.year}'


def _bo_dau_key(text):
    """'Không Đạt' -> 'khongdat', 'Đạt' -> 'dat' (so khớp không dấu, không khoảng trắng)."""
    import unicodedata
    t = str(text or '').lower().replace('đ', 'd')
    return ''.join(c for c in unicodedata.normalize('NFD', t) if unicodedata.category(c) != 'Mn' and not c.isspace())


def _trang_thai_dot(dot, today=None):
    """Gắn nhãn trạng thái + tên môn cho 1 đợt thi (dict từ exam-service)."""
    today = today or datetime.now().date().isoformat()
    start, end = (dot.get('ngay_bat_dau') or '')[:10], (dot.get('ngay_ket_thuc') or '')[:10]
    if start and end and start <= today <= end:
        dot['trang_thai_hien_tai'], dot['trang_thai_label'], dot['trang_thai_tone'] = 1, 'Đang diễn ra', 'success'
    elif start and start > today:
        dot['trang_thai_hien_tai'], dot['trang_thai_label'], dot['trang_thai_tone'] = 2, 'Sắp diễn ra', 'warning'
    else:
        dot['trang_thai_hien_tai'], dot['trang_thai_label'], dot['trang_thai_tone'] = 0, 'Đã kết thúc', 'secondary'
    loai = dot.get('loai')
    dot['loai_display'] = LOAI_DOT_NGAN.get(loai, loai or '')
    dot['loai_day_du'] = LOAI_DOT_DAY_DU.get(loai, loai or '')
    dot['mon_thi'] = MON_THEO_LOAI.get(loai, 'CDR_NGOAI_NGU')
    return dot


def _parse_ngay_vn(value):
    if not value:
        return None
    if hasattr(value, 'year') and not isinstance(value, str):
        return value if not hasattr(value, 'date') else value.date()
    txt = str(value).strip()[:10]
    for fmt in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%y'):
        try:
            return datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    return None


def lich_thi_cua_sinh_vien(lich_su_thi, dot_map, today=None, so_ngay_giu=45):
    """Lịch thi hiển thị cho thí sinh: bản ghi có ngày/phòng thi và CHƯA có kết quả.
    Sắp thi xếp trước (gần nhất lên đầu), sau đó là các buổi đã thi trong `so_ngay_giu` ngày (chờ kết quả)."""
    today = today or datetime.now().date()
    sap, da = [], []
    for item in lich_su_thi:
        if not (item.get('ngay_thi') or item.get('phong_thi') or item.get('ngay_thi_2')):
            continue
        if item.get('diem_tong') is not None or item.get('xep_loai'):
            continue
        dot = dot_map.get(item.get('dot_thi')) or {}
        item['dot_thi_ten'] = dot.get('ten_dot', item.get('dot_thi_ten', ''))
        item['dot_thi_thu'] = bool(dot.get('thi_thu'))
        item['dot_nam_hoc'] = dot.get('nam_hoc', '')
        item['mon_thi_display'] = TEN_MON.get(item.get('mon_thi'), item.get('mon_thi') or '')
        ngays = sorted(n for n in (_parse_ngay_vn(item.get('ngay_thi')), _parse_ngay_vn(item.get('ngay_thi_2'))) if n)
        sap_toi = [n for n in ngays if n >= today]
        if sap_toi or not ngays:
            item['ngay_gan_nhat'] = sap_toi[0] if sap_toi else None
            item['con_ngay'] = (sap_toi[0] - today).days if sap_toi else None
            item['da_thi'] = False
            sap.append(item)
        elif (today - ngays[-1]).days <= so_ngay_giu:
            item['ngay_gan_nhat'] = ngays[-1]
            item['con_ngay'] = None
            item['da_thi'] = True
            da.append(item)
    sap.sort(key=lambda x: (x['ngay_gan_nhat'] is None, x['ngay_gan_nhat'] or today))
    da.sort(key=lambda x: x['ngay_gan_nhat'], reverse=True)
    return sap + da


def _auth_headers(request):
    token = get_access_token(request)
    return {'Authorization': f'Bearer {token}'} if token else {}


from .access import (admin_required, backoffice_required, superadmin_required, teacher_required,  # noqa: E402
                     vai_tro, QUAN_TRI, CAN_BO)
from .audit import ghi_nhat_ky  # noqa: E402
from . import kqt as kqt_api  # noqa: E402


# ----- CẤU HÌNH SERVICE URLs (DÙNG BIẾN MÔI TRƯỜNG) -----
STUDENT_SERVICE = os.getenv('STUDENT_SERVICE_URL', 'http://127.0.0.1:8001/api/')
EXAM_SERVICE = os.getenv('EXAM_SERVICE_URL', 'http://127.0.0.1:8003/api/')
CERT_SERVICE = os.getenv('CERTIFICATE_SERVICE_URL', 'http://127.0.0.1:8004/api/')
TRAINING_SERVICE = os.getenv('TRAINING_SERVICE_URL', 'http://127.0.0.1:8002/api/')
NOTIFICATION_SERVICE = os.getenv('NOTIFICATION_SERVICE_URL', 'http://127.0.0.1:8005/api/')
CMS_SERVICE = os.getenv('CMS_SERVICE_URL', 'http://127.0.0.1:8006/api/')
REPORT_SERVICE = os.getenv('REPORT_SERVICE_URL', 'http://127.0.0.1:8007/api/')

# ===== PERFORMANCE HELPERS (parallel + cache) =====
from concurrent.futures import ThreadPoolExecutor, as_completed as _as_completed
from django.core.cache import cache as _cache

def _cached_get_json(url, ttl=60, timeout=8):
    """GET API + cache trong ttl giay."""
    key = f"api_cache:v{_cache_ver()}:{url}"      # đổi phiên bản sau mỗi lần nhập dữ liệu -> thấy ngay dữ liệu mới
    val = _cache.get(key)
    if val is not None:
        return val
    try:
        r = requests.get(url, headers=_svc_headers(), timeout=timeout)
        val = r.json() if r.status_code == 200 else None
    except Exception:
        val = None
    if val is not None:
        _cache.set(key, val, ttl)
    return val


def parallel_get_json(urls, ttl=60, timeout=8):
    """GET nhieu URL song song + cache. Return {url: data}."""
    results = {}
    to_fetch = []
    ver = _cache_ver()
    for url in urls:
        key = f"api_cache:v{ver}:{url}"
        cached = _cache.get(key)
        if cached is not None:
            results[url] = cached
        else:
            to_fetch.append(url)
    if to_fetch:
        with ThreadPoolExecutor(max_workers=min(8, len(to_fetch))) as ex:
            futures = {ex.submit(requests.get, u, headers=_svc_headers(), timeout=timeout): u for u in to_fetch}
            for fu in _as_completed(futures):
                u = futures[fu]
                try:
                    r = fu.result()
                    data = r.json() if r.status_code == 200 else None
                except Exception:
                    data = None
                _cache.set(f"api_cache:v{ver}:{u}", data, ttl)
                results[u] = data
    return results


def _scope_key(request):
    """Khoá cache theo phạm vi dữ liệu: cán bộ khoa / CVHT không dùng chung cache với toàn trường."""
    user = getattr(request, 'user', None)
    role = vai_tro(user)
    profile = getattr(user, 'profile', None) if role else None
    if role == 'khoa':
        return f'khoa{getattr(profile, "khoa_id", "")}'
    if role == 'teacher':
        return 'lop' + str(abs(hash(getattr(profile, 'lop_phu_trach', '') or '')))
    return 'all'


def _cache_ver():
    return _cache.get('api_cache_ver') or 0


def xoa_cache_du_lieu():
    """Sau khi nhập dữ liệu (sinh viên, lịch thi, điểm, kết quả TATC): bỏ dữ liệu lưu tạm của các trang quản trị
    để trang chi tiết đợt, báo cáo thấy ngay sinh viên / kết quả vừa nhập (không phải chờ hết thời gian lưu tạm)."""
    try:
        _cache.incr('api_cache_ver')
    except ValueError:
        _cache.set('api_cache_ver', 1, None)
    try:                                   # bộ xét CĐR (student-service) cũng bỏ dữ liệu lưu tạm
        requests.post(STUDENT_SERVICE + 'cdr/lam-moi/', headers=_svc_headers(), timeout=3)
    except requests.RequestException:
        pass


def parallel_api_get(request, urls, ttl=60, timeout=30):
    """Parallel API GET co JWT auth (cho admin views). Return {url: data}."""
    headers = _auth_headers(request)
    scope = f'{_scope_key(request)}:v{_cache_ver()}'
    results = {}
    to_fetch = []
    for url in urls:
        key = f"api_cache:{scope}:{url}"
        cached = _cache.get(key)
        if cached is not None:
            results[url] = cached
        else:
            to_fetch.append(url)
    if to_fetch:
        with ThreadPoolExecutor(max_workers=min(8, len(to_fetch))) as ex:
            futures = {ex.submit(requests.get, u, headers=headers, timeout=timeout): u for u in to_fetch}
            for fu in _as_completed(futures):
                u = futures[fu]
                try:
                    r = fu.result()
                    data = r.json() if r.status_code == 200 else None
                except Exception:
                    data = None
                if data is not None:          # không cache lỗi (401/timeout) -> lần sau gọi lại
                    _cache.set(f"api_cache:{scope}:{u}", data, ttl)
                results[u] = data
    return results

# ===== END PERFORMANCE HELPERS =====


# ----- HÀM GỌI API CHUNG -----
def call_api(request, method, url, data=None, files=None, params=None):
    """Gọi API của service kèm JWT còn hạn; gặp 401 thì cấp token mới và thử lại 1 lần."""
    def _send(token):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        m = method.upper()
        if m == 'GET':
            return requests.get(url, headers=headers, params=params, timeout=90)
        if m == 'DELETE':
            return requests.delete(url, headers=headers, params=params, timeout=10)
        if m not in ('POST', 'PUT', 'PATCH'):
            return None
        fn = getattr(requests, m.lower())
        if files:
            headers.pop('Content-Type', None)
            return fn(url, headers=headers, data=data, files=files, timeout=300 if m == 'POST' else 30)
        return fn(url, headers=headers, json=data, timeout=10)

    try:
        resp = _send(get_access_token(request))
        if (resp is not None and resp.status_code == 401 and not files
                and getattr(request, 'user', None) and request.user.is_authenticated):
            resp = _send(get_access_token(request, force_new=True))
        return resp
    except requests.exceptions.RequestException:
        return None


# ================================================================
# VIEWS CHO ADMIN (namespace: admin_mofi)
# ================================================================

def _as_list_of(data, sinh_vien_id=None):
    """Chuẩn hoá dữ liệu API thành list; nếu có sinh_vien_id thì CHỈ giữ bản ghi của sinh viên đó.
    Lớp bảo vệ thêm ở gateway: không để sinh viên thấy dữ liệu của người khác
    kể cả khi service phía sau bỏ qua tham số lọc."""
    if isinstance(data, dict):
        data = data.get('results', [])
    if not isinstance(data, list):
        return []
    if sinh_vien_id is None:
        return data
    return [x for x in data if str(x.get('sinh_vien_id')) == str(sinh_vien_id)]


# ----- ĐĂNG KÝ LỚP: chuẩn hoá dữ liệu từ training-service để hiển thị -----
TRANG_THAI_DANG_KY = {
    'PENDING': ('Chờ duyệt', 'warning'),
    'DA_DUYET': ('Đã duyệt', 'success'),
    'APPROVED': ('Đã duyệt', 'success'),
    'TU_CHOI': ('Từ chối', 'danger'),
    'REJECTED': ('Từ chối', 'danger'),
}


def _enrich_registrations(request, registrations, lops=None):
    """Gắn tên sinh viên, tên lớp, nhãn trạng thái cho danh sách DangKyLop (API chỉ trả id)."""
    registrations = registrations or []
    if not registrations:
        return []
    urls = [STUDENT_SERVICE + 'sinhvien/']
    if lops is None:
        urls.append(TRAINING_SERVICE + 'lop/')
    res = parallel_api_get(request, urls, ttl=120)

    def _lst(data):
        if isinstance(data, dict):
            data = data.get('results', [])
        return data if isinstance(data, list) else []

    sv_map = {sv.get('id'): sv for sv in _lst(res.get(urls[0]))}
    if lops is None:
        lops = _lst(res.get(urls[1]))
    lop_map = {l.get('id'): l for l in lops}

    out = []
    for dk in registrations:
        sv = sv_map.get(dk.get('sinh_vien_id')) or {}
        lop = lop_map.get(dk.get('lop')) or {}
        label, tone = TRANG_THAI_DANG_KY.get(dk.get('trang_thai'), (dk.get('trang_thai') or '-', 'secondary'))
        out.append({
            'id': dk.get('id'),
            'sinh_vien': {
                'ho_ten': sv.get('ho_ten') or f"SV #{dk.get('sinh_vien_id', '')}",
                'ma_sv': sv.get('ma_sv', ''),
            },
            'lop_hoc': {'id': dk.get('lop'), 'ten_lop': lop.get('ten_lop') or f"Lớp #{dk.get('lop', '')}",
                        'ma_lop': lop.get('ma_lop', '')},
            'hanh_dong': 'Đăng ký lớp',
            'thoi_gian': dk.get('ngay_dang_ky'),
            'thoi_gian_dk': dk.get('ngay_dang_ky'),
            'trang_thai': dk.get('trang_thai'),
            'trang_thai_label': label,
            'trang_thai_tone': tone,
        })
    return out


# ----- DASHBOARD -----
def _tong_dang_ky_thi(data):
    """Tóm tắt đăng ký dự thi CĐR cho trang tổng quan: đợt đang mở, số chờ nộp / đã nộp, số chờ hoàn lệ phí."""
    if not isinstance(data, dict):
        return {}
    mo = [d for d in data.get('dot') or [] if d.get('dang_mo')]
    return {'dot_mo': len(mo), 'cho_nop': sum((d.get('dem') or {}).get('DA_DANG_KY', 0) for d in mo),
            'da_nop': sum((d.get('dem') or {}).get('DA_DOI_SOAT', 0) for d in mo), 'cho_hoan': data.get('cho_hoan', 0)}


# ----- DASHBOARD -----
@backoffice_required
def admin_mofi_dashboard(request):
    """Admin dashboard - parallel + cache."""
    urls = [
        REPORT_SERVICE + 'dashboard/',
        REPORT_SERVICE + 'chua-dat-chuan/?loai=nn',
        REPORT_SERVICE + 'thong-ke-theo-khoa/',
        TRAINING_SERVICE + 'dangky/',
        TRAINING_SERVICE + 'lop/',
        CERT_SERVICE + 'chungchi/',
        EXAM_SERVICE + 'dotthi/',
        REPORT_SERVICE + 'chua-dat-chuan/?loai=th',
        TRAINING_SERVICE + 'dangky/bd/canh-bao/',
        CERT_SERVICE + 'chungnhan/dem/',
        EXAM_SERVICE + 'dangkythi/dot/',
    ]
    res = parallel_api_get(request, urls, ttl=60)
    # Lớp bồi dưỡng CĐR: hình thức nào đủ sĩ số tối thiểu -> cảnh báo cán bộ ngay khi đăng nhập
    canh_bao_bd = [x for x in (res.get(urls[8]) or []) if isinstance(x, dict) and x.get('du')] \
        if isinstance(res.get(urls[8]), list) else []
    for x in canh_bao_bd:
        x['du_ds'] = [h for h in x.get('hinh_thuc') or [] if h.get('du')]

    def _as_list(data):
        if isinstance(data, dict):
            data = data.get('results', [])
        return data if isinstance(data, list) else []

    dash_data = res.get(urls[0]) or {}
    total_students = dash_data.get('tong_sinh_vien', 0) if isinstance(dash_data, dict) else 0

    # CĐR Ngoại ngữ và CĐR Tin học xét riêng: hai danh sách chưa đạt, hai tỷ lệ (không có chỉ số "đạt cả hai")
    chua_dat = {}
    for mon, url in (('nn', urls[1]), ('th', urls[7])):
        data = res.get(url) or {}
        data = data if isinstance(data, dict) else {}
        chua_dat[mon] = {'ds': data.get('results', [])[:7], 'so': data.get('count', 0)}

    thong_ke_khoa = res.get(urls[2]) or []
    if not isinstance(thong_ke_khoa, list):
        thong_ke_khoa = []

    chart_data = {'labels': [], 'cdr_nn': {'da_dat': [], 'chua_dat': []}, 'cdr_th': {'da_dat': [], 'chua_dat': []}}
    chart_data['labels'] = [item.get('ten_khoa', '') for item in thong_ke_khoa]
    chart_data['cdr_nn']['da_dat']   = [item.get('dat_ngoai_ngu', 0) for item in thong_ke_khoa]
    chart_data['cdr_nn']['chua_dat'] = [item.get('tong_sv', 0) - item.get('dat_ngoai_ngu', 0) for item in thong_ke_khoa]
    chart_data['cdr_th']['da_dat']   = [item.get('dat_tin_hoc', 0) for item in thong_ke_khoa]
    chart_data['cdr_th']['chua_dat'] = [item.get('tong_sv', 0) - item.get('dat_tin_hoc', 0) for item in thong_ke_khoa]

    # --- Đăng ký lớp / lớp / chứng chỉ: số liệu thật thay cho số 0 cố định ---
    dang_ky = _as_list(res.get(urls[3]))
    lops = _as_list(res.get(urls[4]))
    chung_chi = _as_list(res.get(urls[5]))

    active_classes = sum(1 for l in lops if str(l.get('trang_thai', '')).upper() in ('OPEN', 'MO', 'DANG_MO'))
    pending = [dk for dk in dang_ky if dk.get('trang_thai') == 'PENDING']

    dang_ky_sorted = sorted(dang_ky, key=lambda dk: dk.get('ngay_dang_ky') or '', reverse=True)
    recent = dang_ky_sorted[:10]
    pending_recent = [dk for dk in dang_ky_sorted if dk.get('trang_thai') == 'PENDING'][:5]

    recent_activities = _enrich_registrations(request, recent, lops)
    pending_registrations_list = _enrich_registrations(request, pending_recent, lops)

    # --- Đợt thi: chia "Sắp diễn ra" / "Gần đây" như khối Sự kiện của humg.edu.vn ---
    LOAI_DOT = LOAI_DOT_NGAN
    today_iso = datetime.now().date().isoformat()
    dot_sap_toi, dot_gan_day, dot_dang_dien_ra = [], [], []
    for d in _as_list(res.get(urls[6])):
        start = (d.get('ngay_bat_dau') or '')[:10]
        end = (d.get('ngay_ket_thuc') or start)[:10]
        d['loai_display'] = LOAI_DOT.get(d.get('loai'), d.get('loai') or '')
        d['ngay'] = start[8:10] if len(start) == 10 else '--'
        d['thang'] = str(int(start[5:7])) if len(start) == 10 else ''
        if start and start <= today_iso <= end:
            d['trang_thai_label'], d['trang_thai_tone'] = 'Đang diễn ra', 'success'
            dot_dang_dien_ra.append(d)
            dot_sap_toi.append(d)
        elif start and start > today_iso:
            d['trang_thai_label'], d['trang_thai_tone'] = 'Sắp diễn ra', 'warning'
            dot_sap_toi.append(d)
        else:
            d['trang_thai_label'], d['trang_thai_tone'] = 'Đã kết thúc', 'secondary'
            dot_gan_day.append(d)
    dot_sap_toi.sort(key=lambda d: d.get('ngay_bat_dau') or '')
    dot_gan_day.sort(key=lambda d: d.get('ngay_bat_dau') or '', reverse=True)

    tong_khoa = len(thong_ke_khoa)
    dash = dash_data if isinstance(dash_data, dict) else {}
    ti_le = {'nn': dash.get('ti_le_nn', 0), 'th': dash.get('ti_le_th', 0)}
    so_dat = {'nn': dash.get('dat_ngoai_ngu', 0), 'th': dash.get('dat_tin_hoc', 0)}

    context = {
        'total_students': total_students,
        'active_classes': active_classes,
        'pending_registrations': len(pending),
        'certificates_issued': len(chung_chi),
        'cc_cho_duyet': sum(1 for cc in chung_chi if isinstance(cc, dict) and cc.get('trang_thai') == 'CHO'),
        'chua_dat': chua_dat,
        'ti_le': ti_le,
        'so_dat': so_dat,
        'recent_activities': recent_activities,
        'pending_registrations_list': pending_registrations_list,
        'thong_ke_khoa': thong_ke_khoa,
        'chart_data': chart_data,
        'dot_sap_toi': dot_sap_toi[:5],
        'dot_gan_day': dot_gan_day[:5],
        'so_dot_sap_toi': len(dot_sap_toi),
        'so_dot_gan_day': len(dot_gan_day),
        'dot_dang_dien_ra': dot_dang_dien_ra,
        'tong_khoa': tong_khoa,
        'canh_bao_bd': canh_bao_bd,
        'cn_dem': res.get(urls[9]) if isinstance(res.get(urls[9]), dict) else {},
        'dkt_tong': _tong_dang_ky_thi(res.get(urls[10])),
    }
    return render(request, 'admin/admin_dashboard.html', context)


@backoffice_required
def report_dashboard(request):
    """Trang báo cáo thống kê chi tiết"""
    import json as _json
    khoa_filter = request.GET.get('khoa', '')
    khoa_tsv_filter = request.GET.get('khoa_tsv', '')
    report_type = request.GET.get('report_type', 'tong_quan')

    # 1. Dashboard stats tu report-service
    dashboard_data = {}
    resp = call_api(request, 'GET', REPORT_SERVICE + 'dashboard/')
    if resp and resp.status_code == 200:
        dashboard_data = resp.json() or {}

    tong_sinh_vien = dashboard_data.get('tong_sinh_vien', 0)
    dat_ngoai_ngu = dashboard_data.get('dat_ngoai_ngu', 0)
    dat_tin_hoc = dashboard_data.get('dat_tin_hoc', 0)
    # CĐR Ngoại ngữ và CĐR Tin học xét riêng – không có chỉ số "đạt cả hai"
    ti_le_nn = dashboard_data.get('ti_le_nn', 0)
    ti_le_th = dashboard_data.get('ti_le_th', 0)
    nguy_co_nn = dashboard_data.get('so_luong_canh_bao_nn', 0)
    nguy_co_th = dashboard_data.get('so_luong_canh_bao_th', 0)

    # 2. Students
    students = []
    resp = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/')
    if resp and resp.status_code == 200:
        raw = resp.json()
        if isinstance(raw, dict):
            raw = raw.get('results', [])
        students = raw or []

    co_email = 0; khong_email = 0; co_nganh = 0; khong_nganh = 0
    for sv in students:
        if sv.get('email_truong') or sv.get('email_ca_nhan'):
            co_email += 1
        else:
            khong_email += 1
        if sv.get('nganh_info') or sv.get('nganh'):
            co_nganh += 1
        else:
            khong_nganh += 1

    # 3. Thong ke theo khoa (transform sang fields template can)
    theo_khoa_raw = []
    resp = call_api(request, 'GET', REPORT_SERVICE + 'thong-ke-theo-khoa/')
    if resp and resp.status_code == 200:
        theo_khoa_raw = resp.json() or []
        if isinstance(theo_khoa_raw, dict):
            theo_khoa_raw = theo_khoa_raw.get('results', [])

    thong_ke_khoa = []
    for x in theo_khoa_raw:
        thong_ke_khoa.append({
            'ten_khoa': x.get('ten_khoa', ''),
            'tong_sv': x.get('tong_sv', 0),
            'da_dat_nn': x.get('dat_ngoai_ngu', 0),
            'da_dat_th': x.get('dat_tin_hoc', 0),
            'ti_le_nn': x.get('ti_le_nn', 0),
            'ti_le_th': x.get('ti_le_th', 0),
        })

    # 4. Theo nganh
    nganh_count = {}
    for sv in students:
        nganh = sv.get('nganh_info') or sv.get('nganh') or {}
        ten_nganh = nganh.get('ten_nganh', 'Chưa xác định') if isinstance(nganh, dict) else 'Chưa xác định'
        nganh_count[ten_nganh] = nganh_count.get(ten_nganh, 0) + 1
    theo_nganh = [{'nganh_dao_tao__ten_nganh': k, 'total': v} for k, v in nganh_count.items()]
    theo_nganh.sort(key=lambda x: x['total'], reverse=True)

    # 5. Khoa tuyen sinh
    khoa_ts_count = {}
    for sv in students:
        khoa_ts = sv.get('khoa_hoc', 'Không xác định')
        khoa_ts_count[khoa_ts] = khoa_ts_count.get(khoa_ts, 0) + 1
    theo_khoa_tuyen_sinh = [{'khoa_tuyen_sinh': k, 'total': v} for k, v in khoa_ts_count.items()]

    # 6. DS khoa cho filter dropdown
    ds_khoa = []
    resp_k = call_api(request, 'GET', STUDENT_SERVICE + 'khoa/')
    if resp_k and resp_k.status_code == 200:
        ds_khoa = resp_k.json() or []
        if isinstance(ds_khoa, dict):
            ds_khoa = ds_khoa.get('results', [])

    # 7. Chart JSON
    cdr_nganh_chart = None
    if theo_nganh:
        cdr_nganh_chart = {
            'labels': [str(x.get('nganh_dao_tao__ten_nganh', ''))[:25] for x in theo_nganh[:10]],
            'values': [x.get('total', 0) for x in theo_nganh[:10]]
        }

    tien_do_khoa_chart = None
    if thong_ke_khoa:
        tien_do_khoa_chart = {
            'labels': [str(x.get('ten_khoa', ''))[:20] for x in thong_ke_khoa[:15]],
            'nn': [x.get('ti_le_nn', 0) for x in thong_ke_khoa[:15]],
            'th': [x.get('ti_le_th', 0) for x in thong_ke_khoa[:15]]
        }

    so_sanh_khoa_chart = None
    if thong_ke_khoa:
        so_sanh_khoa_chart = {
            'labels': [str(x.get('ten_khoa', ''))[:20] for x in thong_ke_khoa[:15]],
            'nn': [x.get('da_dat_nn', 0) for x in thong_ke_khoa[:15]],
            'th': [x.get('da_dat_th', 0) for x in thong_ke_khoa[:15]]
        }

    # 8. Kết quả thi theo đợt: 8 đợt đã có kết quả gần nhất (không tính thi thử)
    ket_qua_dot_chart = None
    dots = _cached_get_json(EXAM_SERVICE + 'dotthi/', ttl=120) or []
    dots = dots.get('results', []) if isinstance(dots, dict) else dots
    hom_nay = datetime.now().date().isoformat()
    dots = sorted((d for d in dots if not d.get('thi_thu') and (d.get('ngay_bat_dau') or '') <= hom_nay),
                  key=lambda d: d.get('ngay_bat_dau') or '', reverse=True)[:8]
    if dots:
        urls = {d['id']: f"{EXAM_SERVICE}lichsuthi/?dot_thi={d['id']}" for d in dots}
        data = parallel_get_json(list(urls.values()), ttl=120)
        nhan, dau, truot = [], [], []
        for d in reversed(dots):
            rows = data.get(urls[d['id']]) or []
            rows = rows.get('results', []) if isinstance(rows, dict) else rows
            co_kq = [r for r in rows if r.get('diem_tong') is not None or r.get('xep_loai')]
            if not co_kq:
                continue
            nhan.append(f"{LOAI_DOT_NGAN.get(d.get('loai'), d.get('loai') or '')} đợt {d.get('so_dot') or ''} "
                        f"{d.get('nam_hoc') or ''}".strip())
            dau.append(sum(1 for r in co_kq if r.get('ket_qua_dat')))
            truot.append(sum(1 for r in co_kq if not r.get('ket_qua_dat')))
        if nhan:
            ket_qua_dot_chart = {'labels': nhan, 'dau': dau, 'truot': truot}

    context = {
        'pham_vi_vai_tro': 'Toàn hệ thống',
        'khoa_filter': khoa_filter,
        'khoa_tsv_filter': khoa_tsv_filter,
        'report_type': report_type,
        'tong_sinh_vien': tong_sinh_vien,
        'dat_ngoai_ngu': dat_ngoai_ngu,
        'dat_tin_hoc': dat_tin_hoc,
        'ti_le_nn': ti_le_nn,
        'ti_le_th': ti_le_th,
        'nguy_co_nn': nguy_co_nn,
        'nguy_co_th': nguy_co_th,
        'co_email': co_email,
        'khong_email': khong_email,
        'co_nganh': co_nganh,
        'khong_nganh': khong_nganh,
        'theo_khoa': theo_khoa_raw,
        'thong_ke_khoa': thong_ke_khoa,
        'ds_khoa': ds_khoa,
        'theo_nganh': theo_nganh,
        'theo_khoa_tuyen_sinh': theo_khoa_tuyen_sinh,
        'theo_khoa_va_khoa': [],
        'top_sinh_vien': [],
        'recent_activities': [],
        'cdr_nganh_data': _json_trong_script(cdr_nganh_chart) if cdr_nganh_chart else 'null',
        'ket_qua_dot_thi_data': _json_trong_script(ket_qua_dot_chart) if ket_qua_dot_chart else 'null',
        'tien_do_khoa_data': _json_trong_script(tien_do_khoa_chart) if tien_do_khoa_chart else 'null',
        'so_sanh_khoa_data': _json_trong_script(so_sanh_khoa_chart) if so_sanh_khoa_chart else 'null',
    }
    return render(request, 'admin/reports/report_dashboard.html', context)

@admin_required
def khoa_list(request):
    resp = call_api(request, 'GET', STUDENT_SERVICE + 'khoa/')
    khoas = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/system/khoa_list.html', {'danh_sach_khoa': khoas})

@admin_required
def khoa_create(request):
    if request.method == 'POST':
        data = {
            'ma_khoa': request.POST.get('ma_khoa'),
            'ten_khoa': request.POST.get('ten_khoa'),
        }
        resp = call_api(request, 'POST', STUDENT_SERVICE + 'khoa/', data=data)
        if resp and resp.status_code == 201:
            messages.success(request, 'Thêm khoa thành công!')
            return redirect('khoa_list')
        else:
            messages.error(request, 'Thêm khoa thất bại!')
    return render(request, 'admin/system/khoa_form.html', {'instance': None})

@admin_required
def khoa_edit(request, pk):
    if request.method == 'POST':
        data = {
            'ma_khoa': request.POST.get('ma_khoa'),
            'ten_khoa': request.POST.get('ten_khoa'),
        }
        resp = call_api(request, 'PUT', STUDENT_SERVICE + f'khoa/{pk}/', data=data)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật khoa thành công!')
            return redirect('khoa_list')
        else:
            messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', STUDENT_SERVICE + f'khoa/{pk}/')
    khoa = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/system/khoa_form.html', {'instance': khoa})

@admin_required
def khoa_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', STUDENT_SERVICE + f'khoa/{pk}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa khoa thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('khoa_list')


# ----- QUẢN LÝ NGÀNH ĐÀO TẠO -----
@admin_required
def nganh_list(request):
    resp = call_api(request, 'GET', STUDENT_SERVICE + 'nganh/')
    ds_nganh = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/system/nganh_list.html', {'ds_nganh': ds_nganh})

@admin_required
def nganh_create(request):
    khoa_resp = call_api(request, 'GET', STUDENT_SERVICE + 'khoa/')
    khoas = khoa_resp.json() if khoa_resp and khoa_resp.status_code == 200 else []
    if request.method == 'POST':
        data = {
            'ma_nganh': request.POST.get('ma_nganh'),
            'ten_nganh': request.POST.get('ten_nganh'),
            'khoa': request.POST.get('khoa') or None,
            'khoa_id': request.POST.get('khoa') or None,
            'loai_nganh': request.POST.get('loai_nganh') or 'THUONG',
            'thoi_gian_dao_tao_nam': request.POST.get('thoi_gian_dao_tao_nam') or 4,
            'is_active': request.POST.get('is_active') == 'on',
        }
        resp = call_api(request, 'POST', STUDENT_SERVICE + 'nganh/', data=data)
        if resp and resp.status_code == 201:
            messages.success(request, 'Thêm ngành thành công!')
            return redirect('nganh_list')
        else:
            messages.error(request, 'Thêm ngành thất bại!')
    return render(request, 'admin/system/nganh_form.html', {'instance': None, 'khoas': khoas})

@admin_required
def nganh_edit(request, pk):
    khoa_resp = call_api(request, 'GET', STUDENT_SERVICE + 'khoa/')
    khoas = khoa_resp.json() if khoa_resp and khoa_resp.status_code == 200 else []
    if request.method == 'POST':
        data = {
            'ma_nganh': request.POST.get('ma_nganh'),
            'ten_nganh': request.POST.get('ten_nganh'),
            'khoa': request.POST.get('khoa') or None,
            'khoa_id': request.POST.get('khoa') or None,
            'loai_nganh': request.POST.get('loai_nganh') or 'THUONG',
            'thoi_gian_dao_tao_nam': request.POST.get('thoi_gian_dao_tao_nam') or 4,
            'is_active': request.POST.get('is_active') == 'on',
        }
        resp = call_api(request, 'PUT', STUDENT_SERVICE + f'nganh/{pk}/', data=data)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật ngành thành công!')
            return redirect('nganh_list')
        else:
            messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', STUDENT_SERVICE + f'nganh/{pk}/')
    nganh = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/system/nganh_form.html', {'instance': nganh, 'khoas': khoas})

@admin_required
def nganh_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', STUDENT_SERVICE + f'nganh/{pk}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa ngành thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('nganh_list')


# ----- QUẢN LÝ DANH MỤC CHỨNG CHỈ -----
@admin_required
def chungchi_list(request):
    resp = call_api(request, 'GET', CERT_SERVICE + 'danhmuc/')
    danh_sach = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/certificates/chungchi_list.html', {'danh_sach': danh_sach})

@admin_required
def chungchi_create(request):
    if request.method == 'POST':
        # Khớp model DanhMucChungChi của certificate-service
        data = {
            'ma_danh_muc': (request.POST.get('ma_danh_muc') or '').strip(),
            'ten_danh_muc': (request.POST.get('ten_danh_muc') or '').strip(),
            'loai': request.POST.get('loai') or 'NGOAI_NGU',
            'bac': request.POST.get('bac') or 1,
            'dung_cho_tien_tien': request.POST.get('loai', 'NGOAI_NGU') == 'NGOAI_NGU' and request.POST.get('dung_cho_tien_tien') == 'on',
        }
        resp = call_api(request, 'POST', CERT_SERVICE + 'danhmuc/', data=data)
        if resp and resp.status_code == 201:
            messages.success(request, 'Thêm danh mục chứng chỉ thành công!')
            return redirect('chungchi_list')
        else:
            messages.error(request, 'Thêm thất bại!')
    return render(request, 'admin/certificates/chungchi_form.html', {'instance': None})

@admin_required
def chungchi_edit(request, pk):
    if request.method == 'POST':
        # Khớp model DanhMucChungChi của certificate-service
        data = {
            'ma_danh_muc': (request.POST.get('ma_danh_muc') or '').strip(),
            'ten_danh_muc': (request.POST.get('ten_danh_muc') or '').strip(),
            'loai': request.POST.get('loai') or 'NGOAI_NGU',
            'bac': request.POST.get('bac') or 1,
            'dung_cho_tien_tien': request.POST.get('loai', 'NGOAI_NGU') == 'NGOAI_NGU' and request.POST.get('dung_cho_tien_tien') == 'on',
        }
        resp = call_api(request, 'PUT', CERT_SERVICE + f'danhmuc/{pk}/', data=data)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật thành công!')
            return redirect('chungchi_list')
        else:
            messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', CERT_SERVICE + f'danhmuc/{pk}/')
    instance = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/certificates/chungchi_form.html', {'instance': instance})

@admin_required
def chungchi_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', CERT_SERVICE + f'danhmuc/{pk}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('chungchi_list')


# ----- TIÊU CHÍ CĐR -----

# ----- QUẢN LÝ ĐỢT THI -----
@admin_required
def dot_thi_list(request):
    resp = call_api(request, 'GET', EXAM_SERVICE + 'dotthi/')
    dot_this = resp.json() if resp and resp.status_code == 200 else []
    if isinstance(dot_this, dict):
        dot_this = dot_this.get('results', [])
    today = datetime.now().date()
    for dt in dot_this:
        _trang_thai_dot(dt, today.isoformat())
    loc_mon = request.GET.get('mon') or ''
    loc_nam = request.GET.get('nam_hoc') or ''
    nam_hoc_co = sorted({d.get('nam_hoc') for d in dot_this if d.get('nam_hoc')}, reverse=True)
    if loc_mon:
        dot_this = [d for d in dot_this if d.get('loai') == loc_mon or (loc_mon == 'TDNN' and d.get('loai') == 'TIN_CHI')]
    if loc_nam:
        dot_this = [d for d in dot_this if d.get('nam_hoc') == loc_nam]
    dot_this.sort(key=lambda d: d.get('ngay_bat_dau') or '', reverse=True)

    nam_nay = _nam_hoc_hien_tai(today)
    y0 = int(nam_nay[:4])
    return render(request, 'admin/exams/dot_thi_list.html', {
        'dot_this': dot_this,
        'loai_choices': [(k, LOAI_DOT_DAY_DU[k]) for k in LOAI_DOT_TAO],
        'nam_hoc_choices': [f'{y}-{y + 1}' for y in range(y0 + 1, y0 - 3, -1)],
        'nam_hoc_mac_dinh': nam_nay,
        'so_dot_choices': [(i, SO_LA_MA[i]) for i in range(1, 13)],
        'ma_loai_dot': MA_LOAI_DOT,
        'today': today.isoformat(),
        'loc_mon': loc_mon,
        'loc_nam': loc_nam,
        'nam_hoc_co': nam_hoc_co,
        'mo_form': request.GET.get('tao') == '1',
    })

@admin_required
def dot_thi_create(request):
    """Tạo đợt thi cho MỘT môn: đợt số + năm học + môn (+ thi thử). Mã/tên đợt tự sinh nếu bỏ trống."""
    if request.method != 'POST':
        return redirect(f"{reverse_url('dot_thi_list')}?tao=1")
    loai = request.POST.get('loai') or ''
    if loai not in LOAI_DOT_TAO:
        messages.error(request, 'Vui lòng chọn môn thi.')
        return redirect(f"{reverse_url('dot_thi_list')}?tao=1")
    try:
        so_dot = int(request.POST.get('so_dot') or 0) or None
    except ValueError:
        so_dot = None
    nam_hoc = (request.POST.get('nam_hoc') or '').strip()[:9]
    thi_thu = request.POST.get('thi_thu') == '1'
    today = datetime.now().date().isoformat()
    ngay_bd = request.POST.get('ngay_bat_dau') or today
    ngay_kt = request.POST.get('ngay_ket_thuc') or ngay_bd
    if ngay_kt < ngay_bd:
        messages.error(request, 'Ngày kết thúc phải sau hoặc bằng ngày bắt đầu.')
        return redirect(f"{reverse_url('dot_thi_list')}?tao=1")

    so_la_ma = SO_LA_MA[so_dot] if so_dot and so_dot < len(SO_LA_MA) else str(so_dot or '')
    ma_tu_dong = '-'.join(x for x in [MA_LOAI_DOT[loai], 'TT' if thi_thu else '',
                                       f'D{so_dot}' if so_dot else '',
                                       (nam_hoc[2:4] + nam_hoc[7:9]) if len(nam_hoc) == 9 else ''] if x)
    ten_tu_dong = ' '.join(x for x in [f'Đợt {so_la_ma}' if so_la_ma else 'Đợt thi',
                                        f'năm học {nam_hoc}' if nam_hoc else '',
                                        f'– {LOAI_DOT_DAY_DU[loai]}', '(thi thử)' if thi_thu else ''] if x)
    data = {
        'ma_dot': ((request.POST.get('ma_dot') or '').strip() or ma_tu_dong)[:20],
        'ten_dot': ((request.POST.get('ten_dot') or '').strip() or ten_tu_dong)[:200],
        'loai': loai,
        'so_dot': so_dot,
        'nam_hoc': nam_hoc,
        'thi_thu': thi_thu,
        'ngay_bat_dau': ngay_bd,
        'ngay_ket_thuc': ngay_kt,
        # điểm đạt cố định theo quy định, lưu kèm để tham chiếu
        'diem_chuan_ngoai_ngu': DIEM_DAT['CDR_NGOAI_NGU'],
        'diem_liet_ngoai_ngu': 0,
        'diem_chuan_tin_hoc': DIEM_DAT['CDR_TIN_HOC'],
        'diem_liet_tin_hoc': 0,
    }
    resp = call_api(request, 'POST', EXAM_SERVICE + 'dotthi/', data=data)
    if resp is not None and resp.status_code == 201:
        dot = resp.json()
        buoc = 'import file kết quả học TATC' if loai == 'TATC' else 'import file Excel lịch thi'
        messages.success(request, f"Đã tạo đợt {dot.get('ma_dot')} – {LOAI_DOT_DAY_DU[loai]}. Bước tiếp theo: {buoc}.")
        return redirect('dot_thi_detail', pk=dot.get('id'))
    try:
        err = resp.json() if resp is not None else {}
    except ValueError:
        err = {}
    if 'ma_dot' in err:
        messages.error(request, f"Mã đợt \"{data['ma_dot']}\" đã tồn tại, hãy đổi mã khác.")
    else:
        messages.error(request, 'Tạo đợt thi thất bại! Kiểm tra lại thông tin.')
    return redirect(f"{reverse_url('dot_thi_list')}?tao=1")


def _json_trong_script(obj):
    """JSON để nhúng vào thẻ <script> với |safe: thoát < > & để tên khoa / ngành không đóng được thẻ script."""
    return (json.dumps(obj, ensure_ascii=False)
            .replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026'))


def reverse_url(name, *args):
    from django.urls import reverse
    return reverse(name, args=args)


@admin_required
def dot_thi_detail(request, pk):
    resp = call_api(request, 'GET', EXAM_SERVICE + f'dotthi/{pk}/')
    dot_thi = resp.json() if resp and resp.status_code == 200 else None
    if not dot_thi:
        messages.error(request, 'Không tìm thấy đợt thi!')
        return redirect('dot_thi_list')
    _trang_thai_dot(dot_thi)

    resp_lich = call_api(request, 'GET', EXAM_SERVICE + f'lichsuthi/?dot_thi_id={pk}')
    lich_su = resp_lich.json() if resp_lich and resp_lich.status_code == 200 else []
    if isinstance(lich_su, dict):
        lich_su = lich_su.get('results', [])
    # Chỉ giữ thí sinh của ĐÚNG đợt này (không lẫn sinh viên của đợt khác)
    lich_su = [l for l in lich_su if str(l.get('dot_thi')) == str(pk)]

    # Gắn MSSV / họ tên (API chỉ trả sinh_vien_id)
    sv_res = parallel_api_get(request, [STUDENT_SERVICE + 'sinhvien/'], ttl=120)
    sv_list = sv_res.get(STUDENT_SERVICE + 'sinhvien/') or []
    if isinstance(sv_list, dict):
        sv_list = sv_list.get('results', [])
    sv_map = {sv.get('id'): sv for sv in sv_list}
    for l in lich_su:
        sv = sv_map.get(l.get('sinh_vien_id')) or {}
        l['ma_sv'] = sv.get('ma_sv', '')
        l['ho_ten'] = sv.get('ho_ten') or f"SV #{l.get('sinh_vien_id', '')}"

    mon_dot = dot_thi['mon_thi']
    # Đợt mới chỉ có 1 môn; đợt cũ (tạo theo cách trước) có thể còn dữ liệu môn khác -> hiện tab
    mon_co = [m for m in ('TA_DAU_VAO', 'CDR_NGOAI_NGU', 'CDR_TIN_HOC', 'TATC')
              if m == mon_dot or any(l.get('mon_thi') == m for l in lich_su)]
    mon_chon = request.GET.get('mon') if request.GET.get('mon') in mon_co else mon_dot
    ds = [l for l in lich_su if l.get('mon_thi') == mon_chon]

    q = (request.GET.get('q') or '').strip().lower()
    if q:
        ds = [l for l in ds if q in l['ma_sv'].lower() or q in l['ho_ten'].lower() or q in str(l.get('sbd') or '').lower()
              or q in str(l.get('phong_thi') or '').lower() or q in str(l.get('nhom') or '').lower()
              or q in str(l.get('giang_vien') or '').lower()]
    for l in ds:
        l['chuyen_can_dat'] = _bo_dau_key(l.get('chuyen_can')) == 'dat'
    co_diem = [l for l in ds if l.get('diem_tong') is not None]
    thong_ke = {
        'tong': len([l for l in lich_su if l.get('mon_thi') == mon_chon]),
        'co_lich': sum(1 for l in ds if l.get('ngay_thi') or l.get('phong_thi')),
        'co_diem': len(co_diem),
        'dat': sum(1 for l in co_diem if l.get('ket_qua_dat')),
        'so_phong': len({l.get('phong_thi') for l in ds if l.get('phong_thi')}),
    }
    thong_ke['khong_du'] = thong_ke['co_diem'] - thong_ke['dat']
    sort = request.GET.get('sort', 'ten')
    if sort == 'phong':
        ds.sort(key=lambda l: (str(l.get('ngay_thi') or ''), str(l.get('ca_thi') or ''), str(l.get('phong_thi') or ''), l['ho_ten']))
    elif sort == 'mssv':
        ds.sort(key=lambda l: l['ma_sv'])
    elif sort == 'nhom':
        ds.sort(key=lambda l: (str(l.get('nhom') or ''), (l['ho_ten'].split() or [''])[-1].lower()))
    else:   # theo tên (kiểu Việt Nam: tên rồi họ đệm)
        ds.sort(key=lambda l: ((l['ho_ten'].split() or [''])[-1].lower(), l['ho_ten'].lower()))
    page = Paginator(ds, 25).get_page(request.GET.get('p', 1))
    key_lich, key_diem = IMPORT_THEO_LOAI.get(dot_thi.get('loai'), ('lich_thi_nn', 'diem_cdr_nn'))

    return render(request, 'admin/exams/dot_thi_detail.html', {
        'dot_thi': dot_thi,
        'page': page,
        'pkey': 'p',
        'mon_tabs': [(m, TEN_MON[m], sum(1 for l in lich_su if l.get('mon_thi') == m)) for m in mon_co] if len(mon_co) > 1 else [],
        'mon_chon': mon_chon,
        'ten_mon': TEN_MON.get(mon_chon, ''),
        'thong_ke': thong_ke,
        'tong_luot_thi': len(lich_su),
        'search_query': request.GET.get('q', ''),
        'sort_by': sort,
        'diem_dat': dot_thi.get('diem_dat') if dot_thi.get('diem_dat') is not None else DIEM_DAT.get(mon_dot),
        'url_import_lich': reverse_url('dot_thi_import', pk, 'lich-thi') if key_lich else '',
        'url_import_diem': reverse_url('dot_thi_import', pk, 'diem'),
        'la_tatc': mon_dot == 'TATC',
    })


@admin_required
def dot_thi_import(request, pk, kind):
    """Import lịch thi / điểm vào một đợt: môn thi lấy theo đợt."""
    resp = call_api(request, 'GET', EXAM_SERVICE + f'dotthi/{pk}/')
    dot = resp.json() if resp is not None and resp.status_code == 200 else None
    if not dot:
        messages.error(request, 'Không tìm thấy đợt thi!')
        return redirect('dot_thi_list')
    key_lich, key_diem = IMPORT_THEO_LOAI.get(dot.get('loai'), ('lich_thi_nn', 'diem_cdr_nn'))
    if kind == 'lich-thi' and not key_lich:
        messages.info(request, 'Đợt TATC không có lịch thi – chỉ nhập file kết quả học.')
        return redirect('dot_thi_import', pk=pk, kind='diem')
    return import_exam_data(request, key_lich if kind == 'lich-thi' else key_diem, dot_co_dinh=dot)


# ----- IMPORT DỮ LIỆU (Excel) -----
@admin_required
def mau_import_sinh_vien(request):
    """Tải file Excel mẫu import sinh viên (cột bắt buộc + tùy chọn, có sheet hướng dẫn)."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws = wb.active
    ws.title = 'DanhSach'
    cols = [('STT', 6), ('MSSV', 14), ('Họ đệm', 22), ('Tên', 12), ('Ngày sinh', 13), ('Giới tính', 10),
            ('Lớp', 16), ('Ngành', 30), ('Email', 32), ('SĐT', 14), ('Chương trình', 16), ('Hệ đào tạo', 16), ('Miễn CĐR', 12)]
    fill = PatternFill('solid', fgColor='102B4E')
    for i, (name, width) in enumerate(cols, 1):
        c = ws.cell(row=1, column=i, value=name)
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = fill
        c.alignment = Alignment(horizontal='center', vertical='center')
        ws.column_dimensions[c.column_letter].width = width
    ws.append([1, '2121050001', 'Nguyễn Văn', 'An', '15/03/2003', 'Nam', 'DCCTKT66A', 'Kỹ thuật phần mềm',
               '2121050001@student.humg.edu.vn', '0912345678', 'Đại trà', 'Chính quy', ''])
    ws.append([2, '2121050002', 'Trần Thị', 'Bình', '02/11/2003', 'Nữ', 'DCCTKT66A', 'Kỹ thuật phần mềm',
               '', '', 'Chất lượng cao', 'Chính quy', 'NN'])
    ws.freeze_panes = 'A2'
    for col, values in (('K', '"Đại trà,Chất lượng cao,Tiên tiến"'), ('L', '"Chính quy,Vừa làm vừa học,Văn bằng 2,Liên thông"'),
                        ('M', '"NN,CNTT,Cả hai"'), ('F', '"Nam,Nữ"')):
        dv = DataValidation(type='list', formula1=values, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f'{col}2:{col}5000')
    hd = wb.create_sheet('HuongDan')
    huong_dan = [
        ('Cột', 'Bắt buộc', 'Ghi chú'),
        ('MSSV', 'Có', '10 chữ số. Trùng MSSV sẽ cập nhật thông tin, không tạo bản ghi mới.'),
        ('Họ đệm + Tên', 'Có', 'Hoặc dùng một cột "Họ và tên".'),
        ('Lớp', 'Nên có', 'Mã lớp sinh hoạt – dùng để phân quyền cố vấn học tập và báo cáo theo lớp.'),
        ('Ngành', 'Nên có', 'Tên ngành; ngành chưa có sẽ được tạo trong khoa suy ra từ MSSV.'),
        ('Email', 'Không', 'Bỏ trống: hệ thống dùng MSSV@student.humg.edu.vn (dùng để đăng nhập Microsoft 365).'),
        ('Chương trình', 'Không', 'Đại trà (bậc 3) / Chất lượng cao (bậc 4) / Tiên tiến – quyết định bậc ngoại ngữ yêu cầu.'),
        ('Hệ đào tạo', 'Không', 'Chính quy / Vừa làm vừa học / Văn bằng 2 / Liên thông.'),
        ('Miễn CĐR', 'Không', 'NN, CNTT hoặc Cả hai – chỉ ghi khi đã có quyết định miễn.'),
        ('Khóa', '', 'Tự suy ra từ mã lớp hoặc MSSV (năm nhập học); không cần nhập.'),
    ]
    for r in huong_dan:
        hd.append(r)
    for c in hd[1]:
        c.font = Font(bold=True)
    hd.column_dimensions['A'].width, hd.column_dimensions['B'].width, hd.column_dimensions['C'].width = 18, 10, 100
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resp['Content-Disposition'] = 'attachment; filename="mau_import_sinh_vien.xlsx"'
    return resp


@admin_required
def import_excel_student(request):
    if request.method == 'POST':
        # Form gửi trường "file" (bản cũ dùng "excel_file") -> nhận cả hai
        file = request.FILES.get('excel_file') or request.FILES.get('file')
        if not file:
            messages.error(request, 'Vui lòng chọn file!')
            return redirect('import_excel_student')
        if not file.name.lower().endswith(('.xlsx', '.xls')):
            messages.error(request, 'File phải có định dạng .xlsx hoặc .xls')
            return redirect('import_excel_student')
        files = {'file': (file.name, file.read(), file.content_type or 'application/octet-stream')}
        payload = {'sheet_name': request.POST.get('sheet_name', '').strip()} if request.POST.get('sheet_name', '').strip() else None
        resp = call_api(request, 'POST', STUDENT_SERVICE + 'import-students/', data=payload, files=files)
        try:
            data = resp.json() if resp is not None else {}
        except ValueError:
            data = {}
        if resp is not None and resp.status_code == 200:
            xoa_cache_du_lieu()
            messages.success(request, f"Import xong: {data.get('created', 0)} sinh viên mới, {data.get('updated', 0)} cập nhật.")
            errs = data.get('errors') or []
            if errs:
                messages.warning(request, f"{len(errs)} dòng bị bỏ qua, ví dụ: " + '; '.join(errs[:3]))
        elif resp is None:
            messages.error(request, 'Không kết nối được Student Service hoặc quá thời gian xử lý.')
        else:
            messages.error(request, f"Import thất bại: {data.get('error') or data.get('detail') or resp.status_code}")
        return redirect('student_list')
    return render(request, 'admin/students/import_excel.html')

# Điểm đạt (thang 100) – khớp exams.models.DIEM_DAT của exam-service
DIEM_DAT = {'TA_DAU_VAO': 50, 'CDR_NGOAI_NGU': 90, 'CDR_TIN_HOC': 50, 'TATC': 50}
DIEM_DAT_LOAI = {'tdnn': 50, 'cdr_nn': 90, 'cntt': 50, 'tatc': 50}


@admin_required
@require_POST
def dot_thi_qd_cong_nhan(request, pk):
    """Lưu số / ngày QĐ công nhận kết quả của đợt thi (mốc tính hiệu lực 60 tháng)."""
    diem_dat = (request.POST.get('diem_dat') or '').replace(',', '.').strip()
    data = {'so_qd_cong_nhan': request.POST.get('so_qd_cong_nhan', '').strip(),
            'ngay_qd_cong_nhan': request.POST.get('ngay_qd_cong_nhan') or None,
            'diem_dat': float(diem_dat) if diem_dat else None}
    resp = call_api(request, 'PATCH', EXAM_SERVICE + f'dotthi/{pk}/', data=data)
    ok = resp is not None and resp.status_code == 200
    (messages.success if ok else messages.error)(request, 'Đã lưu quyết định công nhận và điểm đạt của đợt.' if ok else 'Lưu thất bại.')
    return redirect('dot_thi_detail', pk=pk)


@admin_required
@require_POST
def dot_thi_tinh_lai(request, pk):
    """Tính lại Đạt/Chưa đạt của cả đợt theo điểm đạt hiện hành."""
    resp = call_api(request, 'POST', EXAM_SERVICE + f'dotthi/{pk}/tinh-lai-ket-qua/')
    try:
        body = resp.json() if resp is not None else {}
    except ValueError:
        body = {}
    if resp is not None and resp.status_code == 200:
        messages.success(request, f"Đã tính lại {body.get('tong', 0)} kết quả ({body.get('thay_doi', 0)} thay đổi) theo điểm đạt TĐNN 50 · CĐR NN 90 · CĐR Tin học 50 · TATC 50 (kèm chuyên cần Đạt).")
    else:
        messages.error(request, 'Không tính lại được kết quả của đợt thi.')
    return redirect('dot_thi_detail', pk=pk)


IMPORT_EXAM_CONFIG = {
    'lich_thi_tdnn': {
        'title': 'Import lịch thi Trình độ ngoại ngữ', 'kind': 'lich', 'mon': 'Trình độ ngoại ngữ (TĐNN)',
        'endpoint': 'import-exam-schedule/', 'params': {'mon_thi': 'TA_DAU_VAO'}, 'loai_dot': ['TDNN', 'TIN_CHI'],
        'columns': ['Mã sinh viên / MSV', 'Họ đệm + Tên', 'NGÀY KT', 'CA KT', 'PHÒNG THI'],
        'optional': ['Lịch thi vấn đáp (NGÀY KT / CA KT / Phòng tập trung)', 'Ghi chú', 'SBD'],
    },
    'lich_thi_nn': {
        'title': 'Import lịch thi Chuẩn đầu ra Ngoại ngữ', 'kind': 'lich', 'mon': 'Chuẩn đầu ra Ngoại ngữ',
        'endpoint': 'import-exam-schedule/', 'params': {'mon_thi': 'CDR_NGOAI_NGU'}, 'loai_dot': ['CDR_NN'],
        'columns': ['Mã sinh viên / MSV', 'Họ đệm + Tên', 'Ngày thi (NGÀY KT / Ngày thi thử)', 'Ca / Thời gian', 'Phòng thi'],
        'optional': ['Lịch thi vấn đáp (NGÀY KT / CA KT / Phòng tập trung)', 'Thời gian đăng nhập MS Teams / SEB', 'Đợt bảo lưu', 'Phần bảo lưu', 'Ghi chú'],
    },
    'lich_thi_cntt': {
        'title': 'Import lịch thi Chuẩn đầu ra CNTT', 'kind': 'lich', 'mon': 'Chuẩn đầu ra CNTT',
        'endpoint': 'import-exam-schedule/', 'params': {'mon_thi': 'CDR_TIN_HOC'}, 'loai_dot': ['CDR_TH'],
        'columns': ['Mã sinh viên', 'Họ đệm + Tên', 'Ngày thi / Ngày thi thử', 'Ca + Thời gian', 'Phòng thi / Tên phòng thi trên Teams'],
        'optional': ['Thời gian đăng nhập HUMG e-Exams', 'Ghi chú/Đợt BL', 'Phần bảo lưu'],
    },
    'diem_tdnn': {
        'title': 'Import điểm Trình độ ngoại ngữ', 'kind': 'diem', 'mon': 'Trình độ ngoại ngữ (TĐNN)',
        'endpoint': 'import-exam-scores/', 'params': {'loai': 'tdnn'}, 'loai_dot': ['TDNN', 'TIN_CHI'],
        'columns': ['Mã sinh viên', 'Họ và tên', 'Nghe', 'Đọc', 'Viết', 'Nói', 'Điểm đánh giá', 'Xếp loại', 'Ghi chú'],
        'optional': ['Khóa', 'SBD'],
    },
    'diem_cdr_nn': {
        'title': 'Import điểm Chuẩn đầu ra Ngoại ngữ', 'kind': 'diem', 'mon': 'Chuẩn đầu ra Ngoại ngữ',
        'endpoint': 'import-exam-scores/', 'params': {'loai': 'cdr_nn'}, 'loai_dot': ['CDR_NN'],
        'columns': ['Mã sinh viên', 'Họ và tên', 'Nghe', 'Đọc', 'Viết', 'Nói', 'Điểm đánh giá', 'Xếp loại', 'Ghi chú'],
        'optional': ['Bảo lưu', 'SBD'],
    },
    'diem_cntt': {
        'title': 'Import điểm Chuẩn đầu ra CNTT', 'kind': 'diem', 'mon': 'Chuẩn đầu ra CNTT',
        'endpoint': 'import-exam-scores/', 'params': {'loai': 'cntt'}, 'loai_dot': ['CDR_TH'],
        'columns': ['Mã sinh viên', 'Họ và tên', 'Trắc nghiệm', 'Thực hành', 'Điểm đánh giá', 'Xếp loại', 'Ghi chú'],
        'optional': ['Bảo lưu', 'SBD'],
    },
    'diem_tatc': {
        'title': 'Import kết quả học Tiếng Anh tăng cường (TATC)', 'kind': 'diem', 'mon': 'Tiếng Anh tăng cường (TATC)',
        'endpoint': 'import-exam-scores/', 'params': {'loai': 'tatc'}, 'loai_dot': ['TATC'],
        'columns': ['Mã SV', 'Họ và Tên', 'Chuyên cần', 'Kết quả kiểm tra', 'Ghi chú (kết luận đủ / không đủ điều kiện)'],
        'optional': ['Khóa', 'Nhóm', 'GV'],
        'ghi_chu_mau': 'Đủ điều kiện học tiếng Anh chính khóa khi chuyên cần Đạt và điểm kiểm tra từ 50. '
                       'Phần mềm tự tính lại và báo những dòng có kết luận trong file khác với quy tắc. Cột "Check HP" không được nhập.',
    },
}


import tempfile as _tempfile
IMPORT_TMP_DIR = os.path.join(_tempfile.gettempdir(), 'humg_import_tmp')


def _import_tmp_save(request, upload):
    """Lưu file tạm cho bước xem trước -> xác nhận. Chỉ token lưu trong session mới mở lại được."""
    import uuid
    os.makedirs(IMPORT_TMP_DIR, exist_ok=True)
    token = uuid.uuid4().hex
    ext = '.xls' if upload.name.lower().endswith('.xls') else '.xlsx'
    path = os.path.join(IMPORT_TMP_DIR, token + ext)
    with open(path, 'wb') as fh:
        for chunk in upload.chunks():
            fh.write(chunk)
    store = request.session.get('import_tmp') or {}
    # giữ tối đa 5 file gần nhất của phiên
    for old in list(store)[:-4]:
        try:
            os.remove(store[old]['path'])
        except (OSError, KeyError, TypeError):
            pass
        store.pop(old, None)
    store[token] = {'path': path, 'name': upload.name}
    request.session['import_tmp'] = store
    return token


def _import_tmp_get(request, token):
    info = (request.session.get('import_tmp') or {}).get(token or '')
    if info and os.path.isfile(info.get('path', '')):
        return info
    return None


def _import_tmp_drop(request, token):
    store = request.session.get('import_tmp') or {}
    info = store.pop(token, None)
    request.session['import_tmp'] = store
    if info:
        try:
            os.remove(info['path'])
        except OSError:
            pass


@admin_required
def import_exam_data(request, loai, dot_co_dinh=None):
    """Import lịch thi / điểm thi theo 2 bước: tải file -> xem trước (chọn sheet) -> xác nhận ghi dữ liệu.
    Mỗi đợt một môn: chỉ liệt kê các đợt đúng môn của loại import này."""
    cfg = IMPORT_EXAM_CONFIG.get(loai)
    if not cfg:
        messages.error(request, 'Loại import không hợp lệ!')
        return redirect('dot_thi_list')

    resp_dot = call_api(request, 'GET', EXAM_SERVICE + 'dotthi/')
    dot_this = resp_dot.json() if resp_dot and resp_dot.status_code == 200 else []
    if isinstance(dot_this, dict):
        dot_this = dot_this.get('results', [])
    dot_this = [_trang_thai_dot(d) for d in dot_this if d.get('loai') in cfg['loai_dot']]
    for d in dot_this:
        d['goi_y'] = True
    dot_this.sort(key=lambda d: d.get('ngay_bat_dau') or '', reverse=True)   # mới nhất trước

    selected = request.POST.get('dot_thi') or request.GET.get('dot') or (str(dot_co_dinh['id']) if dot_co_dinh else '')
    dot_chon = next((d for d in dot_this if str(d.get('id')) == str(selected)), None)
    preview = import_result = None
    token = request.POST.get('token') or ''
    file_name = ''
    sheet = request.POST.get('sheet') or ''
    tao_sv_moi = request.POST.get('tao_sv_moi') == '1'

    if request.method == 'POST':
        action = request.POST.get('action') or 'preview'
        upload = request.FILES.get('excel_file')
        info = None
        if upload:
            if not upload.name.lower().endswith(('.xlsx', '.xls')):
                messages.error(request, 'File phải có định dạng .xlsx hoặc .xls')
            else:
                if token:
                    _import_tmp_drop(request, token)
                token = _import_tmp_save(request, upload)
                info = _import_tmp_get(request, token)
                sheet = ''                       # file mới -> để hệ thống tự chọn sheet
                action = 'preview'
        elif token:
            info = _import_tmp_get(request, token)
            if not info:
                messages.error(request, 'File tạm đã hết hạn, vui lòng chọn lại file Excel.')
                token = ''
        else:
            messages.error(request, 'Vui lòng chọn file Excel!')

        if info and not selected:
            messages.error(request, 'Vui lòng chọn đợt thi!')
        elif info:
            file_name = info['name']
            with open(info['path'], 'rb') as fh:
                content = fh.read()
            files = {'file': (info['name'], content, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
            data = {'dot_thi_id': selected, **cfg['params']}
            if sheet:
                data['sheet'] = sheet
            if action == 'preview':
                data['dry_run'] = '1'
            elif tao_sv_moi:
                data['tao_sv_moi'] = '1'
            resp = call_api(request, 'POST', EXAM_SERVICE + cfg['endpoint'], data=data, files=files)
            try:
                body = resp.json() if resp is not None else {}
            except ValueError:
                body = {}

            if resp is None:
                messages.error(request, 'Không kết nối được Exam Service hoặc quá thời gian xử lý.')
            elif resp.status_code != 200:
                messages.error(request, f"Không đọc được file: {body.get('error') or body.get('detail') or resp.status_code}")
                if body.get('sheets'):
                    preview = {'sheets': body['sheets'], 'invalid': True}
            elif action == 'preview':
                preview = body
                sheet = body.get('sheet') or sheet
            else:
                import_result = {
                    'created': body.get('created', 0),
                    'updated': body.get('updated', 0),
                    'sv_moi': body.get('sv_moi', 0),
                    'skipped': body.get('skipped', []) or [],
                    'errors': body.get('errors', []) or [],
                    'sheet': body.get('sheet') or sheet,
                    'file_name': file_name,
                    'dot_thi_id': selected,
                }
                _import_tmp_drop(request, token)
                token = ''
                total = import_result['created'] + import_result['updated']
                if total:
                    xoa_cache_du_lieu()
                    messages.success(request, f"Đã import {total} sinh viên: {import_result['created']} thêm mới, {import_result['updated']} cập nhật.")
                else:
                    messages.warning(request, 'Không có dòng nào được ghi — xem chi tiết bên dưới.')

    return render(request, 'admin/exams/import_exam.html', {
        'cfg': cfg,
        'loai_import': loai,
        'dot_co_dinh': dot_co_dinh,
        'diem_dat': DIEM_DAT_LOAI.get(cfg['params'].get('loai')) if cfg['kind'] == 'diem' else None,
        'loai': loai,
        'dot_this': dot_this,
        'dot_chon': dot_chon,
        'selected': str(selected),
        'preview': preview,
        'import_result': import_result,
        'token': token,
        'file_name': file_name,
        'sheet': sheet,
        'tao_sv_moi': tao_sv_moi,
    })


# ----- QUẢN LÝ LỚP BỒI DƯỠNG -----
@admin_required
def class_list(request):
    resp = call_api(request, 'GET', TRAINING_SERVICE + 'lop/')
    classes = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/classes/class_list.html', {'classes': classes})

@admin_required
def class_create(request):
    if request.method == 'POST':
        data = {
            'ma_lop': request.POST.get('ma_lop'),
            'ten_lop': request.POST.get('ten_lop'),
            'loai': request.POST.get('loai'),
            'so_luong_toi_da': request.POST.get('so_luong_toi_da') or 30,
            'bat_dau': request.POST.get('bat_dau'),
            'ket_thuc': request.POST.get('ket_thuc'),
            'trang_thai': request.POST.get('trang_thai', 'OPEN'),
        }
        resp = call_api(request, 'POST', TRAINING_SERVICE + 'lop/', data=data)
        if resp and resp.status_code == 201:
            messages.success(request, 'Tạo lớp thành công!')
            return redirect('class_list')
        else:
            messages.error(request, 'Tạo lớp thất bại!')
    return render(request, 'admin/classes/class_form.html', {'instance': None})

@admin_required
def class_edit(request, pk):
    if request.method == 'POST':
        data = {
            'ma_lop': request.POST.get('ma_lop'),
            'ten_lop': request.POST.get('ten_lop'),
            'loai': request.POST.get('loai'),
            'so_luong_toi_da': request.POST.get('so_luong_toi_da') or 30,
            'bat_dau': request.POST.get('bat_dau'),
            'ket_thuc': request.POST.get('ket_thuc'),
            'trang_thai': request.POST.get('trang_thai', 'OPEN'),
        }
        resp = call_api(request, 'PUT', TRAINING_SERVICE + f'lop/{pk}/', data=data)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật lớp thành công!')
            return redirect('class_list')
        else:
            messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', TRAINING_SERVICE + f'lop/{pk}/')
    instance = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/classes/class_form.html', {'instance': instance})

@admin_required
def class_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', TRAINING_SERVICE + f'lop/{pk}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa lớp thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('class_list')

@admin_required
def import_class_list(request):
    if request.method == 'POST':
        lop_id = request.POST.get('lop_id')
        if not lop_id:
            messages.error(request, 'Vui lòng chọn lớp!')
            return redirect('import_class_list')
        file = request.FILES.get('excel_file')
        if not file:
            messages.error(request, 'Vui lòng chọn file!')
            return redirect('import_class_list')
        files = {'file': file}
        data = {'lop_id': lop_id}
        resp = call_api(request, 'POST', TRAINING_SERVICE + f'lop/{lop_id}/import-students/', data=data, files=files)
        if resp and resp.status_code == 200:
            messages.success(request, 'Import danh sách lớp thành công!')
        else:
            messages.error(request, 'Import thất bại!')
        return redirect('class_list')
    resp = call_api(request, 'GET', TRAINING_SERVICE + 'lop/')
    lops = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/classes/import_class_list.html', {'lops': lops})


# ----- QUẢN LÝ BÀI VIẾT (CMS) -----
@login_required
def danh_sach_lop(request):
    """Các lớp đang mở (Cổng sinh viên): lớp bồi dưỡng CĐR đang nhận đăng ký và nhóm học của các đợt đang mở / chờ mở.
    Lấy từ training-service (app dangky) – chỉ thông tin công khai: mã nhóm, lịch, phòng, số chỗ còn, ngày nghỉ."""
    import requests as _rq
    from .dangky_views import DK, _json, _ngay, _thoi_diem
    ma = (request.user.username or '').strip()
    try:
        resp = _rq.get(DK + f'sv/{_rq.utils.quote(ma, safe="")}/lop-dang-mo/', headers=_svc_headers(), timeout=15)
    except _rq.RequestException:
        resp = None
    d = _json(resp, {}) if resp is not None and resp.status_code == 200 else None
    if d is None:
        messages.error(request, 'Hệ thống đăng ký lớp đang bận, vui lòng thử lại sau ít phút.')
        d = {}
    for dot in d.get('dots', []):
        for g in dot.get('groups', []):
            g['bat_dau'], g['ket_thuc'] = _ngay(g.get('study_start')), _ngay(g.get('study_end'))
        dot['mo_luc'] = _thoi_diem(dot.get('campaign', {}).get('start_at'))
        dot['han'] = _thoi_diem(dot.get('campaign', {}).get('end_at'))
    for h in d.get('ngay_nghi', []):
        h['tu'], h['den'] = _ngay(h.get('start_date')), _ngay(h.get('end_date'))
    return render(request, 'students/danh_sach_lop.html', {
        'boi_duong': d.get('boi_duong', []), 'dots': d.get('dots', []), 'ngay_nghi': d.get('ngay_nghi', []),
        'la_sinh_vien': vai_tro(request.user) == 'student'})


# Bài viết, văn bản quy chế (quản trị + cổng thông tin): xem gateway/cms_views.py
# ----- QUẢN LÝ DANH MỤC BÀI VIẾT (CMS) -----
@admin_required
def category_list(request):
    resp = call_api(request, 'GET', CMS_SERVICE + 'danhmuc/')
    categories = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/cms/category_list.html', {'categories': categories})

@admin_required
def category_create(request):
    if request.method == 'POST':
        data = {
            'name': request.POST.get('name') or '',
            'slug': request.POST.get('slug') or '',
            'description': request.POST.get('description') or '',
            'show_on_navbar': request.POST.get('show_on_navbar') == 'on',
            'show_on_homepage': request.POST.get('show_on_homepage') == 'on',
            'is_active': request.POST.get('is_active') == 'on',
            'thu_tu': int(request.POST.get('thu_tu') or 0),
        }
        resp = call_api(request, 'POST', CMS_SERVICE + 'danhmuc/', data=data)
        if resp and resp.status_code == 201:
            messages.success(request, 'Thêm danh mục thành công!')
            return redirect('category_list')
        else:
            messages.error(request, 'Thêm thất bại!')
    return render(request, 'admin/cms/category_form.html', {'instance': None})

@admin_required
def category_edit(request, pk):
    if request.method == 'POST':
        data = {
            'name': request.POST.get('name') or '',
            'slug': request.POST.get('slug') or '',
            'description': request.POST.get('description') or '',
            'show_on_navbar': request.POST.get('show_on_navbar') == 'on',
            'show_on_homepage': request.POST.get('show_on_homepage') == 'on',
            'is_active': request.POST.get('is_active') == 'on',
            'thu_tu': int(request.POST.get('thu_tu') or 0),
        }
        resp = call_api(request, 'PUT', CMS_SERVICE + f'danhmuc/{pk}/', data=data)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật thành công!')
            return redirect('category_list')
        else:
            messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', CMS_SERVICE + f'danhmuc/{pk}/')
    instance = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/cms/category_form.html', {'instance': instance})

@admin_required
def category_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', CMS_SERVICE + f'danhmuc/{pk}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('category_list')


# ----- QUẢN LÝ SLIDER -----
@admin_required
def slider_list(request):
    resp = call_api(request, 'GET', CMS_SERVICE + 'slider/')
    sliders = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/cms/slider_list.html', {'sliders': sliders})

SLIDER_TRUONG_CHU = ('dong_tren', 'dong_duoi', 'mo_ta', 'nhan', 'nut_chinh', 'nut_phu', 'duong_dan_phu')


def _du_lieu_slider(request):
    """Dữ liệu slider từ form; ảnh tải lên (nếu có) lưu qua kho ảnh của CMS rồi lấy đường dẫn /media/...
    Trả (data, lỗi)."""
    P = request.POST
    try:
        thu_tu = int(P.get('thu_tu') or P.get('order') or 0)
    except ValueError:
        thu_tu = 0
    data = {
        'tieu_de': (P.get('tieu_de') or P.get('title') or '').strip(),
        'hinh_anh': (P.get('hinh_anh') or '').strip(),
        'duong_dan': (P.get('duong_dan') or P.get('link_url') or '').strip(),
        'thu_tu': thu_tu,
        'is_active': P.get('is_active') == 'on',
        'hien_chu': P.get('hien_chu') == 'on',
    }
    data.update({k: (P.get(k) or '').strip() for k in SLIDER_TRUONG_CHU})
    f = request.FILES.get('anh') or request.FILES.get('image')
    if f:
        resp = call_api(request, 'POST', CMS_SERVICE + 'anh-tai-len/',
                        files={'upload': (f.name, f, f.content_type or 'image/jpeg')})
        if resp is None or resp.status_code != 201:
            loi = 'Tải ảnh thất bại.'
            try:
                d = resp.json() if resp is not None else {}
                loi = ' '.join(str(v[0] if isinstance(v, list) else v) for v in d.values()) or loi
            except Exception:
                pass
            return data, loi
        data['hinh_anh'] = (resp.json() or {}).get('url') or data['hinh_anh']
    if not data['hinh_anh']:
        return data, 'Cần chọn ảnh tải lên hoặc nhập URL ảnh.'
    return data, None


@admin_required
def slider_create(request):
    data = {}
    if request.method == 'POST':
        data, loi = _du_lieu_slider(request)
        if loi:
            messages.error(request, loi)
        else:
            resp = call_api(request, 'POST', CMS_SERVICE + 'slider/', data=data)
            if resp and resp.status_code == 201:
                messages.success(request, 'Thêm slider thành công!')
                return redirect('slider_list')
            messages.error(request, 'Thêm thất bại!')
    return render(request, 'admin/cms/slider_form.html', {'instance': data or None})


@admin_required
def slider_edit(request, pk):
    if request.method == 'POST':
        data, loi = _du_lieu_slider(request)
        if loi:
            messages.error(request, loi)
            return render(request, 'admin/cms/slider_form.html', {'instance': dict(data, id=pk)})
        resp = call_api(request, 'PUT', CMS_SERVICE + f'slider/{pk}/', data=data)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật thành công!')
            return redirect('slider_list')
        messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', CMS_SERVICE + f'slider/{pk}/')
    instance = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/cms/slider_form.html', {'instance': instance})

@admin_required
def slider_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', CMS_SERVICE + f'slider/{pk}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('slider_list')


# ----- QUẢN LÝ QUICKLINK -----
@admin_required
def quicklink_list(request):
    resp = call_api(request, 'GET', CMS_SERVICE + 'quicklink/')
    quicklinks = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/cms/quicklink_list.html', {'quicklinks': quicklinks})

@admin_required
def quicklink_create(request):
    if request.method == 'POST':
        data = {
            'ten': request.POST.get('title') or request.POST.get('ten') or '',
            'duong_dan': request.POST.get('url') or request.POST.get('duong_dan') or '',
            'thu_tu': int(request.POST.get('order') or request.POST.get('thu_tu') or 0),
            'is_active': request.POST.get('is_active') == 'on',
        }
        files = None
        if 'image' in request.FILES:
            files = {'image': request.FILES['image']}
        resp = call_api(request, 'POST', CMS_SERVICE + 'quicklink/', data=data, files=files)
        if resp and resp.status_code == 201:
            messages.success(request, 'Thêm quicklink thành công!')
            return redirect('quicklink_list')
        else:
            messages.error(request, 'Thêm thất bại!')
    return render(request, 'admin/cms/quicklink_form.html', {'instance': None})

@admin_required
def quicklink_edit(request, pk):
    if request.method == 'POST':
        data = {
            'ten': request.POST.get('title') or request.POST.get('ten') or '',
            'duong_dan': request.POST.get('url') or request.POST.get('duong_dan') or '',
            'thu_tu': int(request.POST.get('order') or request.POST.get('thu_tu') or 0),
            'is_active': request.POST.get('is_active') == 'on',
        }
        files = None
        if 'image' in request.FILES:
            files = {'image': request.FILES['image']}
        resp = call_api(request, 'PUT', CMS_SERVICE + f'quicklink/{pk}/', data=data, files=files)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật thành công!')
            return redirect('quicklink_list')
        else:
            messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', CMS_SERVICE + f'quicklink/{pk}/')
    instance = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/cms/quicklink_form.html', {'instance': instance})

@admin_required
def quicklink_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', CMS_SERVICE + f'quicklink/{pk}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('quicklink_list')


# ----- QUẢN LÝ THÔNG BÁO -----
@admin_required
def thongbao_list(request):
    resp = call_api(request, 'GET', NOTIFICATION_SERVICE + 'thongbao/')
    thong_baos = resp.json() if resp and resp.status_code == 200 else []
    context = {
        'thong_baos': thong_baos,
        'tong_thong_bao': len(thong_baos),
        'dang_hien_thi': sum(1 for tb in thong_baos if tb.get('is_active')),
        'tong_sv_chua_dat_nn': 0,
        'tong_sv_chua_dat_th': 0,
    }
    return render(request, 'admin/reports/thongbao_list.html', context)

@admin_required
def thongbao_create(request):
    if request.method == 'POST':
        data = {
            'tieu_de': request.POST.get('tieu_de'),
            'noi_dung': request.POST.get('noi_dung'),
            'loai': request.POST.get('loai'),
            'doi_tuong': request.POST.get('doi_tuong'),
            'ngay_bat_dau': request.POST.get('ngay_bat_dau'),
            'ngay_ket_thuc': request.POST.get('ngay_ket_thuc'),
            'is_active': request.POST.get('is_active') == 'on',
        }
        resp = call_api(request, 'POST', NOTIFICATION_SERVICE + 'thongbao/', data=data)
        if resp and resp.status_code == 201:
            xoa_cache_du_lieu()             # trang Tổng quan sinh viên thấy ngay
            messages.success(request, 'Tạo thông báo thành công!')
            return redirect('thongbao_list')
        else:
            messages.error(request, 'Tạo thất bại!')
    return render(request, 'admin/reports/thongbao_form.html', {'instance': None})

@admin_required
def thongbao_edit(request, pk):
    if request.method == 'POST':
        data = {
            'tieu_de': request.POST.get('tieu_de'),
            'noi_dung': request.POST.get('noi_dung'),
            'loai': request.POST.get('loai'),
            'doi_tuong': request.POST.get('doi_tuong'),
            'ngay_bat_dau': request.POST.get('ngay_bat_dau'),
            'ngay_ket_thuc': request.POST.get('ngay_ket_thuc'),
            'is_active': request.POST.get('is_active') == 'on',
        }
        resp = call_api(request, 'PUT', NOTIFICATION_SERVICE + f'thongbao/{pk}/', data=data)
        if resp and resp.status_code == 200:
            xoa_cache_du_lieu()             # trang Tổng quan sinh viên thấy ngay
            messages.success(request, 'Cập nhật thành công!')
            return redirect('thongbao_list')
        else:
            messages.error(request, 'Cập nhật thất bại!')
    resp = call_api(request, 'GET', NOTIFICATION_SERVICE + f'thongbao/{pk}/')
    instance = resp.json() if resp and resp.status_code == 200 else None
    return render(request, 'admin/reports/thongbao_form.html', {'instance': instance})

@admin_required
def thongbao_delete(request, pk):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', NOTIFICATION_SERVICE + f'thongbao/{pk}/')
        if resp and resp.status_code == 204:
            xoa_cache_du_lieu()             # trang Tổng quan sinh viên thấy ngay
            messages.success(request, 'Xóa thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('thongbao_list')


# ----- QUẢN LÝ TÀI KHOẢN VÀ NHÓM QUYỀN -----
@superadmin_required
def user_list(request):
    users = User.objects.select_related('profile').prefetch_related('groups').order_by('-is_superuser', 'username')
    role = request.GET.get('role')
    if role:
        users = users.filter(profile__role=role)
    else:
        users = users.exclude(profile__role='student')       # mặc định ẩn hàng nghìn tài khoản sinh viên
    q = (request.GET.get('q') or '').strip()
    if q:
        from django.db.models import Q
        users = users.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q))
    return render(request, 'admin/system/user_list.html', {'users': users[:500]})


def _luu_vai_tro(request, user):
    from users.models import UserProfile
    try:
        profile = user.profile          # dùng đúng instance đã cache: signal post_save(User) lưu lại user.profile
    except UserProfile.DoesNotExist:
        profile = UserProfile.objects.create(user=user)
    role = request.POST.get('role') or profile.role or 'student'
    if role not in dict(UserProfile.ROLE_CHOICES):
        role = 'student'
    profile.role = role
    khoa_id = request.POST.get('khoa_id')
    profile.khoa_id = int(khoa_id) if role == 'khoa' and khoa_id and khoa_id.isdigit() else None
    profile.ten_khoa = ''
    if profile.khoa_id:
        khoas = _cached_get_json(STUDENT_SERVICE + 'khoa/', ttl=300) or []
        profile.ten_khoa = next((k.get('ten_khoa', '') for k in khoas if k.get('id') == profile.khoa_id), '')
    profile.lop_phu_trach = (request.POST.get('lop_phu_trach') or '').strip() if role == 'teacher' else ''
    profile.save()
    User.objects.filter(pk=user.pk).update(is_staff=role in CAN_BO)


def _user_form_ctx(user=None):
    from users.models import UserProfile
    profile = getattr(user, 'profile', None) if user else None
    return {
        'groups': Group.objects.all(),
        'role_choices': UserProfile.ROLE_CHOICES,
        'khoas': _cached_get_json(STUDENT_SERVICE + 'khoa/', ttl=300) or [],
        'prof_role': getattr(profile, 'role', 'staff') if user else 'staff',
        'prof_khoa_id': getattr(profile, 'khoa_id', None),
        'prof_lops': getattr(profile, 'lop_phu_trach', ''),
    }

@superadmin_required
def user_create(request):
    if request.method == 'POST':
        from .security import dat_co_doi_mat_khau, tao_mat_khau_tam
        username = request.POST.get('username')
        password = tao_mat_khau_tam()
        email = request.POST.get('email', '')
        first_name = request.POST.get('first_name', '')
        last_name = request.POST.get('last_name', '')
        is_active = request.POST.get('is_active') == 'on'
        groups = request.POST.getlist('groups')
        username = (username or '').strip()
        if not username:
            messages.error(request, 'Vui lòng nhập tên đăng nhập.')
        elif User.objects.filter(username=username).exists():
            messages.error(request, f'Tên đăng nhập "{username}" đã tồn tại.')
        else:
            user = User.objects.create_user(username=username, password=password, email=email,
                                            first_name=first_name, last_name=last_name, is_active=is_active)
            if groups:
                user.groups.set(groups)
            _luu_vai_tro(request, user)
            dat_co_doi_mat_khau(user, True)
            ghi_nhat_ky(request, 'create', doi_tuong=f'user:{username}', chi_tiet='Tạo tài khoản, cấp mật khẩu tạm')
            messages.success(request, f'Tạo tài khoản {username} thành công. Mật khẩu tạm: {password} – '
                                      f'chỉ hiện một lần, người dùng phải đổi ở lần đăng nhập đầu.')
            return redirect('user_list')
    ctx = _user_form_ctx()
    ctx['instance'] = None
    return render(request, 'admin/system/user_form.html', ctx)

@superadmin_required
@require_POST
def user_reset_password(request, pk):
    """Quản trị đặt lại mật khẩu: cấp mật khẩu tạm ngẫu nhiên, người dùng phải đổi khi đăng nhập."""
    from .security import dat_co_doi_mat_khau, tao_mat_khau_tam
    user = get_object_or_404(User, pk=pk)
    mat_khau = tao_mat_khau_tam()
    user.set_password(mat_khau)
    user.save(update_fields=['password'])
    dat_co_doi_mat_khau(user, True)
    ghi_nhat_ky(request, 'reset_password', doi_tuong=f'user:{user.username}', chi_tiet='Đặt lại mật khẩu tạm')
    messages.success(request, f'Đã đặt lại mật khẩu cho {user.username}. Mật khẩu tạm: {mat_khau} – chỉ hiện một lần, '
                              f'người dùng phải đổi ở lần đăng nhập tới.')
    return redirect('user_edit', pk=pk)


@superadmin_required
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        user.username = (request.POST.get('username') or user.username).strip()
        user.email = request.POST.get('email', '')
        user.first_name = request.POST.get('first_name', '')
        user.last_name = request.POST.get('last_name', '')
        user.is_active = request.POST.get('is_active') == 'on'
        user.groups.set(request.POST.getlist('groups'))
        user.save()
        _luu_vai_tro(request, user)
        get_access_token(request, force_new=True) if user == request.user else None
        messages.success(request, 'Cập nhật tài khoản thành công!')
        return redirect('user_list')
    ctx = _user_form_ctx(user)
    ctx.update({'instance': user, 'selected_group_ids': list(user.groups.values_list('id', flat=True))})
    return render(request, 'admin/system/user_form.html', ctx)

@superadmin_required
def group_list(request):
    groups = Group.objects.all()
    return render(request, 'admin/system/group_list.html', {'groups': groups})

@superadmin_required
def group_create(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        group = Group.objects.create(name=name)
        group.permissions.set(request.POST.getlist('permissions'))
        messages.success(request, 'Tạo nhóm quyền thành công!')
        return redirect('group_list')
    from django.contrib.auth.models import Permission
    permissions = Permission.objects.select_related('content_type').all()
    return render(request, 'admin/system/group_form.html', {'instance': None, 'permissions': permissions})

@superadmin_required
def group_edit(request, pk):
    group = get_object_or_404(Group, pk=pk)
    if request.method == 'POST':
        group.name = request.POST.get('name')
        group.permissions.set(request.POST.getlist('permissions'))
        group.save()
        messages.success(request, 'Cập nhật nhóm quyền thành công!')
        return redirect('group_list')
    from django.contrib.auth.models import Permission
    permissions = Permission.objects.select_related('content_type').all()
    return render(request, 'admin/system/group_form.html', {
        'instance': group, 'permissions': permissions,
        'selected_perm_ids': list(group.permissions.values_list('id', flat=True)),
    })


# ================================================================
# VIEWS CHO PORTAL (students/)
# ================================================================

# Tiêu chí mặc định khi chưa cấu hình (khớp DEFAULT_TIEU_CHI của student-service)
TIEU_CHI_MAC_DINH = {'ten': 'Mặc định', 'bac_ngoai_ngu': 3, 'yeu_cau_tin_hoc': True, 'hieu_luc_thang': 60}


def quy_dinh_cdr(ttl=300):
    """Tóm tắt chuẩn đầu ra theo cấu hình: tiêu chí CĐR đang áp dụng (Quản trị > Tiêu chí CĐR) + điểm đạt."""
    tcs = _cached_get_json(STUDENT_SERVICE + 'tieu-chi/', ttl=ttl) or []
    if isinstance(tcs, dict):
        tcs = tcs.get('results', [])
    tcs = [t for t in tcs if isinstance(t, dict) and t.get('is_active', True)] or [TIEU_CHI_MAC_DINH]
    # tiêu chí chung = không giới hạn ngành / loại ngành / chương trình; không có thì lấy tiêu chí bậc thấp nhất
    chung = next((t for t in tcs if not (t.get('nganh') or t.get('loai_nganh') or t.get('chuong_trinh'))), None) \
        or min(tcs, key=lambda t: t.get('bac_ngoai_ngu') or 3)
    bac = chung.get('bac_ngoai_ngu') or 3
    rieng = []
    for t in tcs:
        if t is chung:
            continue
        b, b_dakl = t.get('bac_ngoai_ngu') or 3, t.get('bac_ngoai_ngu_moc_dakl')
        if b != bac or (b_dakl and b_dakl != b):
            ten = t.get('ten') or t.get('ten_nganh') or ''
            rieng.append({'ten': ten, 'bac': b, 'ten_co_bac': 'bậc' in ten.lower(),
                          'bac_dakl': b_dakl if b_dakl and b_dakl != b else None})
    hieu_luc = sorted({t.get('hieu_luc_thang') or 60 for t in tcs})
    return {
        'bac_nn': bac,
        'bac_rieng': rieng,
        'yeu_cau_th': chung.get('yeu_cau_tin_hoc', True),
        'khong_yeu_cau_th': [t.get('ten') for t in tcs if not t.get('yeu_cau_tin_hoc', True) and t is not chung],
        'hieu_luc_thang': hieu_luc[0] if len(hieu_luc) == 1 else None,
        'hieu_luc_khac_nhau': hieu_luc if len(hieu_luc) > 1 else [],
        'diem_dat_nn': DIEM_DAT['CDR_NGOAI_NGU'],
        'diem_dat_th': DIEM_DAT['CDR_TIN_HOC'],
        'diem_dat_tdnn': DIEM_DAT['TA_DAU_VAO'],
    }


def _sinh_vien_theo_username(username, ttl=120):
    data = _cached_get_json(STUDENT_SERVICE + f'sinhvien/?ma_sv={username}', ttl=ttl)
    if isinstance(data, dict):
        data = data.get('results', [])
    data = [sv for sv in (data or []) if str(sv.get('ma_sv')) == str(username)] or (data or [])[:1]
    return data[0] if data else None


def home(request):
    """Trang chu portal - parallel + cache."""
    urls = [
        CMS_SERVICE + 'slider/',
        CMS_SERVICE + 'quicklink/',
        CMS_SERVICE + 'baiviet/?limit=10',
        CMS_SERVICE + 'danhmuc/?show_on_homepage=true',
        EXAM_SERVICE + 'dotthi/',
    ]
    results = parallel_get_json(urls, ttl=60)

    def _lst(v):
        if isinstance(v, dict):
            v = v.get('results', [])
        return v if isinstance(v, list) else []

    sliders = [x for x in _lst(results.get(urls[0])) if x.get('is_active', True)]
    for x in sliders:
        x['ds_nhan'] = [t.strip() for t in (x.get('nhan') or '').split(',') if t.strip()][:4]
        x.setdefault('hien_chu', True)
    quick_links = [x for x in _lst(results.get(urls[1])) if x.get('is_active', True)]
    latest_posts = _lst(results.get(urls[2]))
    categories = _lst(results.get(urls[3]))

    # Biểu tượng cho liên kết nhanh theo tên
    QL_ICONS = (('lich', 'fa-regular fa-calendar-check'), ('diem', 'fa-solid fa-magnifying-glass-chart'),
                ('tracuu', 'fa-solid fa-magnifying-glass'), ('dangky', 'fa-solid fa-chalkboard-user'),
                ('lop', 'fa-solid fa-chalkboard-user'), ('quyche', 'fa-regular fa-file-lines'),
                ('vanban', 'fa-regular fa-file-lines'), ('chungchi', 'fa-solid fa-certificate'),
                ('tintuc', 'fa-regular fa-newspaper'), ('lienhe', 'fa-solid fa-headset'))
    import unicodedata as _ud
    for ql in quick_links:
        key = _ud.normalize('NFD', (ql.get('ten') or '').lower().replace('đ', 'd'))
        key = ''.join(c for c in key if c.isalnum() and _ud.category(c) != 'Mn')
        ql['icon'] = next((ic for k, ic in QL_ICONS if k in key), 'fa-solid fa-arrow-up-right-from-square')
        ql['noi_bo'] = str(ql.get('duong_dan') or '').startswith('/')

    # Đợt thi sắp tới / đang diễn ra (hiển thị kiểu "sự kiện" như humg.edu.vn)
    from datetime import date as _date
    LOAI_DOT = LOAI_DOT_NGAN
    today_iso = _date.today().isoformat()
    dot_sap_toi = []
    for d in _lst(results.get(urls[4])):
        if (d.get('ngay_ket_thuc') or d.get('ngay_bat_dau') or '') >= today_iso:
            d['loai_display'] = LOAI_DOT.get(d.get('loai'), d.get('loai') or '')
            d['dang_dien_ra'] = (d.get('ngay_bat_dau') or '') <= today_iso
            dot_sap_toi.append(d)
    dot_sap_toi.sort(key=lambda d: d.get('ngay_bat_dau') or '')

    home_blocks = []
    if categories:
        cat_urls = [CMS_SERVICE + f'baiviet/?category={cat.get("id")}&limit=4&gon=1' for cat in categories]
        cat_results = parallel_get_json(cat_urls, ttl=60)
        for cat, url in zip(categories, cat_urls):
            home_blocks.append({
                'category': cat,
                'posts': cat_results.get(url) or [],
            })

    # Sinh viên đã đăng nhập: chào tên + tình trạng chuẩn đầu ra của chính mình
    sv_home = None
    if request.user.is_authenticated and vai_tro(request.user) not in CAN_BO:
        sv = _sinh_vien_theo_username(request.user.username)
        if sv and sv.get('id'):
            url_cdr = STUDENT_SERVICE + f"sinhvien/{sv['id']}/cdr-status/"
            cdr = parallel_api_get(request, [url_cdr], ttl=60).get(url_cdr) or {}
            ten = (sv.get('ho_ten') or '').split()
            sv_home = {'ten_goi': ten[-1] if ten else request.user.username, 'cdr': cdr}

    context = {
        'sv_home': sv_home,
        'slider_posts': sliders,
        'slider_images': [x for x in sliders if x.get('hinh_anh')],
        'quick_links': quick_links,
        'latest_posts': latest_posts,
        'home_blocks': home_blocks,
        'dot_sap_toi': dot_sap_toi[:4],
    }
    return render(request, 'students/home.html', context)


@login_required
def student_dashboard(request):
    """Dashboard sinh vien - parallel + cache."""
    from datetime import datetime as dt, date as date_cls

    def parse_ngay(s):
        if not s:
            return None
        if isinstance(s, date_cls):
            return s
        s = str(s).strip()
        for fmt in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%m/%d/%Y', '%d/%m/%y'):
            try:
                return dt.strptime(s, fmt).date()
            except ValueError:
                continue
        return None

    MON_THI_DISPLAY = TEN_MON
    THU_DISPLAY = {2: 'T2', 3: 'T3', 4: 'T4', 5: 'T5', 6: 'T6', 7: 'T7', 8: 'CN'}

    username = request.user.username

    sv_data = _cached_get_json(STUDENT_SERVICE + f'sinhvien/?ma_sv={username}', ttl=120)
    sinh_vien = None
    if sv_data:
        if isinstance(sv_data, dict):
            sv_data = sv_data.get('results', [])
        sinh_vien = sv_data[0] if sv_data else None

    if not sinh_vien:
        messages.warning(request, 'Không tìm thấy thông tin sinh viên.')
        return render(request, 'students/dashboard.html', {
            'sinh_vien': {}, 'khong_co_ho_so': True, 'ten_goi': username,
            'lich_su_thi': [], 'ket_qua_thi': [], 'chung_chi': [], 'cc_cho_duyet': [],
            'dang_ky_lop': [], 'lop_dang_hoc': [], 'lop_cho_duyet': [],
            'thong_bao_moi': [], 'lich_thi_sap_toi': [], 'danh_muc_cc': [],
            'check_dat_ngoai_ngu': False, 'check_dat_tin_hoc': False, 'bac_yeu_cau_nn': 3,
        })

    sinh_vien_id = sinh_vien.get('id')

    urls = {
        'cdr':       STUDENT_SERVICE + f'sinhvien/{sinh_vien_id}/cdr-status/',
        'lichsuthi': EXAM_SERVICE + f'lichsuthi/?sinh_vien_id={sinh_vien_id}',
        'dotthi':    EXAM_SERVICE + 'dotthi/',
        'chungchi':  CERT_SERVICE + f'chungchi/?sinh_vien_id={sinh_vien_id}',
        'danhmuc':   CERT_SERVICE + 'danhmuc/',
        'dangky':    TRAINING_SERVICE + f'dangky/?sinh_vien_id={sinh_vien_id}',
        'lop':       TRAINING_SERVICE + 'lop/',
        'lichhoc':   TRAINING_SERVICE + 'lich-hoc/',
        'thongbao':  NOTIFICATION_SERVICE + f'thongbao/?sinh_vien_id={sinh_vien_id}&is_active=true',
    }
    res = parallel_get_json(list(urls.values()), ttl=60)
    # Dữ liệu riêng tư thay đổi thường xuyên -> không cache
    rieng = {
        'canhbao': NOTIFICATION_SERVICE + f'canhbao/?sinh_vien_id={sinh_vien_id}&limit=5',
        'tuvan': STUDENT_SERVICE + f'ghi-chu-tu-van/?sinh_vien_id={sinh_vien_id}&sinh_vien_xem_duoc=1',
        'yeucau': NOTIFICATION_SERVICE + f'yeucau/?sinh_vien_id={sinh_vien_id}',
    }
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {k: ex.submit(requests.get, u, headers=_svc_headers(), timeout=8) for k, u in rieng.items()}
        for k, fu in futs.items():
            try:
                r = fu.result()
                res[rieng[k]] = r.json() if r.status_code == 200 else []
            except Exception:
                res[rieng[k]] = []
    canh_bao_sv = _as_list_of(res.get(rieng['canhbao']), sinh_vien_id)
    tu_van_sv = [x for x in (res.get(rieng['tuvan']) or []) if isinstance(x, dict) and str(x.get('sinh_vien')) == str(sinh_vien_id)]
    yeu_cau_sv = _as_list_of(res.get(rieng['yeucau']), sinh_vien_id)
    d = {k: res.get(v) for k, v in urls.items()}
    if not d['cdr']:
        # cdr-status của student-service yêu cầu JWT -> gọi lại kèm token phiên đăng nhập
        d['cdr'] = parallel_api_get(request, [urls['cdr']], ttl=60).get(urls['cdr'])

    cdr = d['cdr'] or {}
    check_nn  = cdr.get('check_dat_ngoai_ngu', False)
    check_th  = cdr.get('check_dat_tin_hoc', False)

    lich_su_thi = _as_list_of(d['lichsuthi'], sinh_vien_id)

    dot_map = {}
    dots = d['dotthi'] or []
    if isinstance(dots, dict):
        dots = dots.get('results', [])
    for dd in dots:
        dot_map[dd.get('id')] = dd

    for item in lich_su_thi:
        dot_id = item.get('dot_thi')
        item['dot_thi_ten'] = dot_map.get(dot_id, {}).get('ten_dot', '') if dot_id else ''
        item['mon_thi_display'] = MON_THI_DISPLAY.get(item.get('mon_thi'), item.get('mon_thi', ''))

    chung_chi = _as_list_of(d['chungchi'], sinh_vien_id)

    danh_muc_cc = d['danhmuc'] or []
    if isinstance(danh_muc_cc, dict):
        danh_muc_cc = danh_muc_cc.get('results', [])

    dang_ky_lop = _as_list_of(d['dangky'], sinh_vien_id)

    lop_map = {}
    lops = d['lop'] or []
    if isinstance(lops, dict):
        lops = lops.get('results', [])
    for l in lops:
        lop_map[l.get('id')] = l

    lich_hoc_map = {}
    lhs = d['lichhoc'] or []
    if isinstance(lhs, dict):
        lhs = lhs.get('results', [])
    for lh in lhs:
        lop_id = lh.get('lop')
        if lop_id:
            lich_hoc_map.setdefault(lop_id, []).append(lh)

    for dk in dang_ky_lop:
        lop_id = dk.get('lop')
        lop = lop_map.get(lop_id, {})
        dk['lop_ten'] = lop.get('ten_lop') or f'Lớp ID {lop_id}'
        dk['lop_loai_display'] = 'Ngoại ngữ' if lop.get('loai') == 'NN' else 'Tin học'
        dk['lop_ngay_khai_giang'] = lop.get('bat_dau', '')

        lhs_lop = lich_hoc_map.get(lop_id, [])
        if lhs_lop:
            thu_list, phong_list = [], []
            for lh in lhs_lop:
                thu = lh.get('thu')
                thu_str = THU_DISPLAY.get(thu, f'T{thu}')
                thu_list.append(f"{thu_str} tiết {lh.get('tiet_bat_dau','')}-{lh.get('tiet_ket_thuc','')}")
                if lh.get('phong_hoc'):
                    phong_list.append(lh['phong_hoc'])
            dk['lop_lich_hoc'] = '; '.join(thu_list)
            dk['lop_phong_hoc'] = ', '.join(sorted(set(phong_list)))
        else:
            dk['lop_lich_hoc'] = ''
            dk['lop_phong_hoc'] = ''

    thong_bao_moi = d['thongbao'] or []
    if isinstance(thong_bao_moi, dict):
        thong_bao_moi = thong_bao_moi.get('results', [])

    today = dt.now().date()
    for item in lich_su_thi:
        item['co_ket_qua'] = item.get('diem_tong') is not None or bool(item.get('xep_loai'))
        dot = dot_map.get(item.get('dot_thi')) or {}
        item['diem_dat'] = dot.get('diem_dat') if dot.get('diem_dat') is not None else DIEM_DAT.get(item.get('mon_thi'))
    # Lịch thi + kết quả: lấy từ kqt.cfi.humg.edu.vn khi đã kết nối; chưa kết nối / kqt lỗi -> dữ liệu nhập trên phần mềm
    du_lieu_kqt = kqt_api.lay_cua_sinh_vien(sinh_vien.get('ma_sv') or username)
    if du_lieu_kqt is not None:
        lich_thi_sap_toi = lich_thi_cua_sinh_vien(du_lieu_kqt['lich_thi'], {}, today)
        ket_qua_thi = du_lieu_kqt['ket_qua']
        for item in ket_qua_thi:
            item['diem_dat'] = DIEM_DAT.get(item.get('mon_thi'))
    else:
        lich_thi_sap_toi = lich_thi_cua_sinh_vien(lich_su_thi, dot_map, today)
        ket_qua_thi = [x for x in lich_su_thi if x.get('co_ket_qua')]
        ket_qua_thi.sort(key=lambda x: x.get('dot_thi') or 0, reverse=True)

    lop_dang_hoc = [dk for dk in dang_ky_lop if dk.get('trang_thai') in ('DA_DUYET', 'APPROVED')]
    lop_cho_duyet = [dk for dk in dang_ky_lop if dk.get('trang_thai') in ('PENDING', 'CHO_DUYET', 'CHO')]
    cc_cho_duyet = [cc for cc in chung_chi if cc.get('trang_thai') == 'CHO']

    ten = (sinh_vien.get('ho_ten') or '').split()
    context = {
        'sinh_vien': sinh_vien,
        'ten_goi': ten[-1] if ten else username,
        'lich_su_thi': lich_su_thi,
        'ket_qua_thi': ket_qua_thi,
        'chung_chi': chung_chi,
        'cc_cho_duyet': cc_cho_duyet,
        'dang_ky_lop': dang_ky_lop,
        'lop_dang_hoc': lop_dang_hoc,
        'lop_cho_duyet': lop_cho_duyet,
        'thong_bao_moi': thong_bao_moi[:5],
        'lich_thi_sap_toi': lich_thi_sap_toi,
        'danh_muc_cc': danh_muc_cc,
        'check_dat_ngoai_ngu': check_nn,
        'check_dat_tin_hoc': check_th,
        'da_mien_cdr': cdr.get('da_mien_cdr', False),
        'bac_yeu_cau_nn': cdr.get('bac_yeu_cau_ngoai_ngu') or 3,
        'cdr': cdr,
        'nguon_kqt': du_lieu_kqt is not None,
        'diem_dat_nn': DIEM_DAT['CDR_NGOAI_NGU'],
        'diem_dat_th': DIEM_DAT['CDR_TIN_HOC'],
        'canh_bao_sv': canh_bao_sv,
        'tu_van_sv': tu_van_sv,
        'yeu_cau_dang_mo': [y for y in yeu_cau_sv if y.get('trang_thai') in ('MOI', 'DANG_XU_LY', 'DA_TRA_LOI')],
        'today': today,
    }
    return render(request, 'students/dashboard.html', context)


def tra_cuu(request):
    """Sinh viên và khách tra cứu trên kqt.cfi.humg.edu.vn; cán bộ tra cứu nội bộ (mọi MSSV trong phạm vi)."""
    url_kqt = kqt_api.trang_tra_cuu()
    if url_kqt and vai_tro(request.user) not in CAN_BO:
        return redirect(url_kqt)
    if not request.user.is_authenticated:
        from django.contrib.auth.views import redirect_to_login
        return redirect_to_login(request.get_full_path())
    return _tra_cuu_noi_bo(request)


def _tra_cuu_noi_bo(request):
    MON_THI = TEN_MON
    LOAI_CC = {'NGOAI_NGU': 'Ngoại ngữ', 'TIN_HOC': 'Tin học'}
    mssv = (request.GET.get('mssv') or '').strip()
    sinh_vien = None
    lich_su_thi, chung_chi, lich_thi_sap_toi, ket_qua_thi = [], [], [], []
    thong_bao = None

    # Sinh viên chỉ được tra cứu kết quả của CHÍNH MÌNH; admin tra cứu được mọi MSSV
    profile = getattr(request.user, 'profile', None)
    la_admin = vai_tro(request.user) in CAN_BO
    if not la_admin:
        if mssv and mssv != request.user.username:
            thong_bao = 'Bạn chỉ được xem kết quả của chính mình. Đã hiển thị kết quả theo MSSV của bạn.'
        mssv = request.user.username
    elif mssv and vai_tro(request.user) in ('teacher', 'khoa'):
        # Cán bộ khoa / CVHT: chỉ tra cứu SV trong phạm vi (hỏi Student Service bằng token có phạm vi của chính họ;
        # phần dưới dùng token dịch vụ nên phải chặn ở đây).
        r = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/', params={'ma_sv': mssv})
        ds = r.json() if r is not None and r.status_code == 200 else []
        ds = ds.get('results', []) if isinstance(ds, dict) else ds
        if not any(sv.get('ma_sv') == mssv for sv in (ds or [])):
            ghi_nhat_ky(request, 'denied', doi_tuong=f'tra_cuu:{mssv}', chi_tiet='Ngoài phạm vi khoa/lớp')
            thong_bao = 'Sinh viên này không thuộc khoa / lớp bạn phụ trách.'
            mssv = ''

    def _lst(data):
        if isinstance(data, dict):
            data = data.get('results', [])
        return data if isinstance(data, list) else []

    if mssv:
        try:
            resp = requests.get(STUDENT_SERVICE + 'sinhvien/', params={'ma_sv': mssv}, timeout=5, headers=_svc_headers())
            if resp.status_code == 200:
                results = _lst(resp.json())
                # Lọc chính xác theo MSSV (phòng khi API bỏ qua tham số lọc)
                results = [sv for sv in results if sv.get('ma_sv') == mssv] or results[:0]
                if results:
                    sinh_vien = results[0]
                else:
                    thong_bao = 'Không tìm thấy sinh viên với MSSV này.'
            else:
                thong_bao = 'Lỗi kết nối đến hệ thống.'
        except requests.exceptions.RequestException:
            thong_bao = 'Lỗi kết nối đến hệ thống.'

    if sinh_vien and sinh_vien.get('id'):
        sv_id = sinh_vien['id']
        urls = {
            'lichsuthi': EXAM_SERVICE + f'lichsuthi/?sinh_vien_id={sv_id}',
            'dotthi': EXAM_SERVICE + 'dotthi/',
            'chungchi': CERT_SERVICE + f'chungchi/?sinh_vien_id={sv_id}',
            'cdr': STUDENT_SERVICE + f'sinhvien/{sv_id}/cdr-status/',
        }
        res = parallel_api_get(request, list(urls.values()), ttl=60)
        dot_map = {d.get('id'): d for d in _lst(res.get(urls['dotthi']))}
        lich_su_thi = _as_list_of(res.get(urls['lichsuthi']), sv_id)
        chung_chi = _as_list_of(res.get(urls['chungchi']), sv_id)
        cdr = res.get(urls['cdr']) or {}

        today = datetime.now().date()
        for item in lich_su_thi:
            item['dot_thi'] = dot_map.get(item.get('dot_thi')) or {'ten_dot': ''}
            item['get_mon_thi_display'] = MON_THI.get(item.get('mon_thi'), item.get('mon_thi') or '')
            try:
                if datetime.strptime(item.get('ngay_thi') or '', '%d/%m/%Y').date() >= today:
                    lich_thi_sap_toi.append(item)
            except ValueError:
                pass
            if item.get('diem_tong') is not None:
                ket_qua_thi.append(item)

        def _max(mon):
            diem = [l.get('diem_tong') or 0 for l in lich_su_thi if l.get('mon_thi') == mon]
            return max(diem) if diem else 0

        for c in chung_chi:
            dm = c.get('danh_muc') or {}
            dm['get_loai_display'] = LOAI_CC.get(dm.get('loai'), dm.get('loai') or '')
            dm['ten_chung_chi'] = dm.get('ten_danh_muc', '')
            c['so_hieu'] = c.get('so_chung_chi', '')
        cc_hop_le = [c for c in chung_chi if c.get('trang_thai') == 'DAT']

        khoa_info = sinh_vien.get('khoa_info') or {}
        sinh_vien.update({
            'mssv': sinh_vien.get('ma_sv', ''),
            'khoa': khoa_info.get('ten_khoa') or sinh_vien.get('khoa') or '',
            'max_diem_dau_vao': _max('TA_DAU_VAO'),
            'co_thi_dau_vao': any(l.get('mon_thi') == 'TA_DAU_VAO' and (l.get('diem_tong') is not None or l.get('xep_loai')) for l in lich_su_thi),
            'dat_dau_vao': any(l.get('mon_thi') == 'TA_DAU_VAO' and l.get('ket_qua_dat') for l in lich_su_thi),
            'max_diem_ngoai_ngu': _max('CDR_NGOAI_NGU'),
            'max_diem_tin_hoc': _max('CDR_TIN_HOC'),
            'has_valid_cert_ngoai_ngu': any((c.get('danh_muc') or {}).get('loai') == 'NGOAI_NGU' for c in cc_hop_le),
            'has_valid_cert_tin_hoc': any((c.get('danh_muc') or {}).get('loai') == 'TIN_HOC' for c in cc_hop_le),
            'check_dat_ngoai_ngu': cdr.get('check_dat_ngoai_ngu', False),
            'check_dat_tin_hoc': cdr.get('check_dat_tin_hoc', False),
        })

    context = {
        'sinh_vien': sinh_vien,
        'lich_su_thi': lich_su_thi,
        'chung_chi': chung_chi,
        'lich_thi_sap_toi': lich_thi_sap_toi,
        'ket_qua_thi': ket_qua_thi,
        'query_mssv': mssv,
        'thong_bao': thong_bao,
        'la_admin': la_admin,
        'quy_dinh': quy_dinh_cdr() if sinh_vien else None,     # ghi chú điểm đạt chỉ hiện cùng bảng CĐR
    }
    return render(request, 'students/tra_cuu.html', context)


def lich_thi(request):
    """Portal: lịch các đợt thi + lịch thi của sinh viên đang đăng nhập."""
    url_kqt = kqt_api.trang_tra_cuu()
    if url_kqt and vai_tro(request.user) not in CAN_BO:
        return redirect(url_kqt)              # lịch thi, đợt thi xem trên kqt.cfi.humg.edu.vn
    LOAI_DOT = LOAI_DOT_NGAN
    MON_THI = TEN_MON
    today = datetime.now().date()

    def _parse(value):
        for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
            try:
                return datetime.strptime(str(value)[:10], fmt).date()
            except (TypeError, ValueError):
                continue
        return None

    dots = _cached_get_json(EXAM_SERVICE + 'dotthi/', ttl=120) or []
    if isinstance(dots, dict):
        dots = dots.get('results', [])
    sap_toi, da_qua = [], []
    for d in dots:
        _trang_thai_dot(d, today.isoformat())
        ket_thuc = _parse(d.get('ngay_ket_thuc')) or _parse(d.get('ngay_bat_dau'))
        (da_qua if ket_thuc and ket_thuc < today else sap_toi).append(d)
    sap_toi.sort(key=lambda d: d.get('ngay_bat_dau') or '')
    da_qua.sort(key=lambda d: d.get('ngay_bat_dau') or '', reverse=True)
    dot_map = {d.get('id'): d for d in dots}

    lich_cua_toi = []
    du_lieu_kqt = kqt_api.lay_cua_sinh_vien(request.user.username) if request.user.is_authenticated else None
    if du_lieu_kqt is not None:
        lich_cua_toi = lich_thi_cua_sinh_vien(du_lieu_kqt['lich_thi'], {}, today)
    elif request.user.is_authenticated:
        sv_data = _cached_get_json(STUDENT_SERVICE + f'sinhvien/?ma_sv={request.user.username}', ttl=120)
        if isinstance(sv_data, dict):
            sv_data = sv_data.get('results', [])
        sinh_vien = sv_data[0] if sv_data else None
        if sinh_vien and sinh_vien.get('id'):
            lst = _as_list_of(_cached_get_json(EXAM_SERVICE + f"lichsuthi/?sinh_vien_id={sinh_vien['id']}", ttl=60),
                              sinh_vien['id'])
            lich_cua_toi = lich_thi_cua_sinh_vien(lst, dot_map, today)

    return render(request, 'students/lich_thi.html', {
        'dot_sap_toi': sap_toi,
        'dot_da_qua': da_qua[:6],
        'lich_cua_toi': lich_cua_toi,
        'nguon_kqt': du_lieu_kqt is not None,
    })


def dang_nhap(request):
    from .security import PHUT_KHOA, bi_khoa, dat_co_doi_mat_khau, ip_cua, mat_khau_yeu, phai_doi_mat_khau
    if request.method == 'POST':
        username = (request.POST.get('mssv') or '').strip()
        password = request.POST.get('password') or ''

        if bi_khoa(username, ip_cua(request)):
            ghi_nhat_ky(request, 'login_locked', chi_tiet=f'username={username}')
            messages.error(request, f'Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau {PHUT_KHOA} phút.')
            from .ms_auth import ms_configured
            return render(request, 'students/login.html', {'ms_enabled': ms_configured()}, status=429)

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            if mat_khau_yeu(password, user):
                dat_co_doi_mat_khau(user, True)

            # Cấp JWT ngay trong phiên (không tự gọi HTTP /api/token/ như trước)
            get_access_token(request, force_new=True)

            messages.success(request, f'Chào mừng {user.get_full_name() or user.username}!')
            _log_activity(request, 'login', 'Đăng nhập hệ thống')
            ghi_nhat_ky(request, 'login', user=user)
            next_url = request.POST.get('next') or request.GET.get('next')
            if phai_doi_mat_khau(user):
                messages.warning(request, 'Mật khẩu hiện tại chưa đủ an toàn hoặc là mật khẩu tạm. Vui lòng đổi mật khẩu mới.')
                return redirect(f"{reverse('doi_mat_khau')}?next={quote(next_url or '')}")
            from .security import url_an_toan
            if url_an_toan(request, next_url, ''):
                return redirect(next_url)
            if vai_tro(user) in CAN_BO:
                return redirect('admin_dashboard')
            return redirect('students:dashboard')
        else:
            ghi_nhat_ky(request, 'login_failed', chi_tiet=f'username={username}')
            messages.error(request, 'Sai tài khoản hoặc mật khẩu. Vui lòng thử lại.')

    from .ms_auth import ms_configured
    return render(request, 'students/login.html', {'ms_enabled': ms_configured()})


@require_GET
def quen_mat_khau(request):
    """Hướng dẫn khi quên mật khẩu, dành cho tài khoản do Trung tâm cấp (MSSV / tên đăng nhập):
    liên hệ Trung tâm để Quản trị cấp lại mật khẩu tạm, người dùng phải đổi ở lần đăng nhập đầu.
    Phần mềm không gửi mật khẩu / link đặt lại qua email. Đăng nhập bằng email trường không thuộc chức năng này."""
    from .security import PHUT_KHOA, SO_LAN_SAI_TOI_DA
    return render(request, 'students/quen_mat_khau.html', {'so_lan_sai': SO_LAN_SAI_TOI_DA, 'phut_khoa': PHUT_KHOA})


def sau_dang_nhap(request):
    """Điểm đến sau khi đăng nhập Microsoft 365: cán bộ vào trang quản trị, sinh viên vào trang cá nhân."""
    if not request.user.is_authenticated:
        return redirect('students:dang_nhap')
    get_access_token(request, force_new=True)
    if vai_tro(request.user) in CAN_BO:
        return redirect('admin_dashboard')
    return redirect('students:dashboard')


def dang_xuat(request):
    if request.user.is_authenticated:
        ghi_nhat_ky(request, 'logout')
    logout(request)
    messages.info(request, 'Bạn đã đăng xuất thành công.')
    return redirect('students:home')

# ====== ADMIN: IMPORT SINH VIÊN VÀO LỚP ======
@admin_required
def import_class_students(request, pk):
    if request.method == 'POST':
        lop_id = pk
        file = request.FILES.get('excel_file')
        if not file:
            messages.error(request, 'Vui lòng chọn file Excel!')
            return redirect('class_list')
        
        files = {'file': file}
        resp = call_api(request, 'POST', TRAINING_SERVICE + f'lop/{lop_id}/import-students/', files=files)
        
        if resp and resp.status_code == 200:
            data = resp.json()
            msg = f"Import thành công! Thêm mới: {data.get('created', 0)}, Đã tồn tại: {data.get('existed', 0)}"
            if data.get('not_found'):
                msg += f", Không tìm thấy: {data.get('not_found')}"
            messages.success(request, msg)
            if data.get('errors'):
                for err in data['errors'][:5]:
                    messages.warning(request, err)
        else:
            messages.error(request, 'Import thất bại! Vui lòng kiểm tra file.')
        return redirect('class_list')
    
    resp = call_api(request, 'GET', TRAINING_SERVICE + f'lop/{pk}/')
    lop = resp.json() if resp and resp.status_code == 200 else None
    if not lop:
        messages.error(request, 'Không tìm thấy lớp học!')
        return redirect('class_list')
    
    return render(request, 'admin/classes/import_students.html', {'lop': lop})


# ====== ADMIN: IMPORT LỊCH HỌC ======
@admin_required
def import_class_schedule(request):
    if request.method == 'POST':
        file = request.FILES.get('excel_file')
        if not file:
            messages.error(request, 'Vui lòng chọn file Excel!')
            return redirect('import_class_schedule')
        
        files = {'file': file}
        resp = call_api(request, 'POST', TRAINING_SERVICE + 'lop/import-schedule/', files=files)
        
        if resp and resp.status_code == 200:
            data = resp.json()
            messages.success(request, f"Import lịch học thành công! {data.get('message', '')}")
            if data.get('errors'):
                for err in data['errors'][:5]:
                    messages.warning(request, err)
        else:
            messages.error(request, 'Import lịch học thất bại! Vui lòng kiểm tra file.')
        return redirect('class_list')
    
    return render(request, 'admin/classes/import_schedule.html')


# ========== QUẢN LÝ SINH VIÊN (ADMIN) ==========

@backoffice_required
def student_list(request):
    search = request.GET.get('q', '')
    page = request.GET.get('page', 1)
    khoa_filter = request.GET.get('khoa', '')

    params = {}
    if search:
        params['search'] = search
    if khoa_filter:
        params['khoa'] = khoa_filter

    resp = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/', params=params)
    if resp and resp.status_code == 200:
        students = resp.json()
        if isinstance(students, dict):
            students = students.get('results', [])
    else:
        students = []

    # Normalize: them full_name alias cho template
    for s in students:
        if 'ho_ten' in s and 'full_name' not in s:
            s['full_name'] = s['ho_ten']

    # Fetch list khoa cho filter dropdown
    list_khoa = []
    try:
        resp_k = call_api(request, 'GET', STUDENT_SERVICE + 'khoa/')
        if resp_k and resp_k.status_code == 200:
            list_khoa = resp_k.json()
            if isinstance(list_khoa, dict):
                list_khoa = list_khoa.get('results', [])
    except Exception:
        pass

    paginator = Paginator(students, 20)
    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    # Trạng thái CĐR Ngoại ngữ / CĐR Tin học (hai chuẩn riêng) của SV trên trang – tính bởi engine CĐR
    ids = [str(sv['id']) for sv in page_obj.object_list if sv.get('id')]
    if ids:
        r = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/bulk-cdr-status/', params={'ids': ','.join(ids)})
        try:
            cdr_map = {x['id']: x for x in (r.json().get('results', []) if r is not None and r.status_code == 200 else [])}
        except (ValueError, AttributeError):
            cdr_map = {}
        for sv in page_obj.object_list:
            c = cdr_map.get(sv.get('id')) or {}
            sv['cdr_nn'] = c.get('trang_thai_nn_label') or ''
            sv['cdr_th'] = c.get('trang_thai_th_label') or ''
            sv['dat_nn'] = bool(c.get('dat_nn'))
            sv['dat_th'] = bool(c.get('dat_th'))

    return render(request, 'admin/students/student_list.html', {
        'sinhviens': page_obj,
        'students': page_obj,
        'list_khoa': list_khoa,
        'search': search,
        'khoa_filter': khoa_filter,
        'paginator': paginator,
    })

@backoffice_required
def student_detail(request, student_id):
    resp = call_api(request, 'GET', STUDENT_SERVICE + f'sinhvien/{student_id}/')
    if resp and resp.status_code == 200:
        student = resp.json()
    else:
        messages.error(request, 'Không tìm thấy sinh viên')
        return redirect('student_list')
    
    cert_resp = call_api(request, 'GET', CERT_SERVICE + 'danhmuc/')
    danh_muc_cc = cert_resp.json() if cert_resp and cert_resp.status_code == 200 else []
    
    reg_resp = call_api(request, 'GET', TRAINING_SERVICE + 'dangky/?sinh_vien_id=' + str(student_id))
    ds_dang_ky = _as_list_of(reg_resp.json() if reg_resp and reg_resp.status_code == 200 else [], student_id)
    
    exam_resp = call_api(request, 'GET', EXAM_SERVICE + 'lichsuthi/?sinh_vien_id=' + str(student_id))
    lich_su_thi = _as_list_of(exam_resp.json() if exam_resp and exam_resp.status_code == 200 else [], student_id)

    # Template dùng tên trường cũ -> ánh xạ từ dữ liệu API của student-service
    cdr_resp = call_api(request, 'GET', STUDENT_SERVICE + f'sinhvien/{student_id}/cdr-status/')
    cdr = cdr_resp.json() if cdr_resp and cdr_resp.status_code == 200 else {}
    student.update({
        'full_name': student.get('ho_ten', ''),
        'ma_sinh_vien': student.get('ma_sv', ''),
        'email': student.get('email_truong') or student.get('email_ca_nhan') or '',
        'sdt': student.get('so_dien_thoai', ''),
        'get_gioi_tinh_display': student.get('gioi_tinh', ''),
        'khoa': student.get('khoa_info') or {},
        'nganh': student.get('nganh_info') or {},
        'lop': {'ten_lop': student.get('lop') or ''},
        'dat_ngoai_ngu': cdr.get('check_dat_ngoai_ngu', student.get('dat_ngoai_ngu', False)),
        'dat_tin_hoc': cdr.get('check_dat_tin_hoc', student.get('dat_tin_hoc', False)),
    })

    dot_resp = parallel_api_get(request, [EXAM_SERVICE + 'dotthi/'], ttl=120)
    dots = dot_resp.get(EXAM_SERVICE + 'dotthi/') or []
    dot_map = {d.get('id'): d for d in (dots if isinstance(dots, list) else [])}
    for item in lich_su_thi:
        dot = dot_map.get(item.get('dot_thi'), {})
        item['dot_thi_ten'] = dot.get('ten_dot', '')
        item['thi_thu'] = dot.get('thi_thu', False)
        item['mon_thi_display'] = TEN_MON.get(item.get('mon_thi'), item.get('mon_thi', ''))
    lich_su_thi.sort(key=lambda x: x.get('dot_thi') or 0, reverse=True)
    cc_resp = call_api(request, 'GET', CERT_SERVICE + f'chungchi/?sinh_vien_id={student_id}')
    chung_chi = _as_list_of(cc_resp.json() if cc_resp is not None and cc_resp.status_code == 200 else [], student_id)
    tv_resp = call_api(request, 'GET', STUDENT_SERVICE + f'ghi-chu-tu-van/?sinh_vien_id={student_id}')
    tu_van = tv_resp.json() if tv_resp is not None and tv_resp.status_code == 200 else []
    cb_resp = call_api(request, 'GET', NOTIFICATION_SERVICE + f'canhbao/?sinh_vien_id={student_id}&limit=10')
    canh_bao = _as_list_of(cb_resp.json() if cb_resp is not None and cb_resp.status_code == 200 else [], student_id)
    tone = {'DAT': 'success', 'MIEN': 'info', 'KHONG_YEU_CAU': 'secondary', 'HET_HAN': 'warning',
            'CHUA_DAT': 'danger', 'CHUA_THI': 'secondary'}
    cdr['tone_nn'] = tone.get(cdr.get('trang_thai_nn'), 'secondary')
    cdr['tone_th'] = tone.get(cdr.get('trang_thai_th'), 'secondary')

    return render(request, 'admin/students/student_detail.html', {
        'student': student,
        'danh_muc_cc': danh_muc_cc,
        'ds_dang_ky': ds_dang_ky,
        'lich_su_thi': lich_su_thi,
        'chung_chi': chung_chi,
        'cdr': cdr,
        'tu_van': tu_van if isinstance(tu_van, list) else [],
        'canh_bao': canh_bao,
        'co_the_tu_van': vai_tro(request.user) in CAN_BO,
    })

@admin_required
def student_create(request):
    from .forms import StudentForm

    # Load khoa + nganh từ API
    khoa_resp = call_api(request, 'GET', STUDENT_SERVICE + 'khoa/')
    khoas = khoa_resp.json() if khoa_resp and khoa_resp.status_code == 200 else []

    nganh_resp = call_api(request, 'GET', STUDENT_SERVICE + 'nganh/')
    nganhs = nganh_resp.json() if nganh_resp and nganh_resp.status_code == 200 else []

    if request.method == 'POST':
        form = StudentForm(request.POST, request.FILES, khoas=khoas, nganhs=nganhs)
        if form.is_valid():
            d = form.cleaned_data
            data = {
                'ma_sv': d['ma_sv'],
                'ho_ten': d['ho_ten'],
                'ngay_sinh': d.get('ngay_sinh').isoformat() if d.get('ngay_sinh') else None,
                'gioi_tinh': d.get('gioi_tinh') or '',
                'email_truong': d.get('email_truong') or None,
                'email_ca_nhan': d.get('email_ca_nhan') or None,
                'so_dien_thoai': d.get('so_dien_thoai') or '',
                'khoa': int(d['khoa']) if d.get('khoa') else None,
                'nganh': int(d['nganh']) if d.get('nganh') else None,
                'khoa_hoc': d.get('khoa_hoc') or '',
                'nam_nhap_hoc': d.get('nam_nhap_hoc') or None,
                'lop': d.get('lop') or '',
                'chuong_trinh': d.get('chuong_trinh') or 'DAI_TRA',
                'he_dao_tao': d.get('he_dao_tao') or 'CHINH_QUY',
                'da_mien_cdr': bool(d.get('da_mien_cdr')),
                'mien_ngoai_ngu': bool(d.get('mien_ngoai_ngu')),
                'mien_tin_hoc': bool(d.get('mien_tin_hoc')),
                'ly_do_mien': d.get('ly_do_mien') or '',
                'so_qd_mien': d.get('so_qd_mien') or '',
            }
            files = None
            if 'anh_dai_dien' in request.FILES:
                files = {'anh_dai_dien': request.FILES['anh_dai_dien']}

            resp = call_api(request, 'POST', STUDENT_SERVICE + 'sinhvien/', data=data, files=files)
            if resp and resp.status_code in [200, 201]:
                messages.success(request, 'Thêm sinh viên thành công!')
                return redirect('student_list')
            else:
                err = resp.text[:300] if resp else 'Không kết nối được service'
                messages.error(request, f'Thêm sinh viên thất bại: {err}')
        else:
            messages.error(request, 'Vui lòng kiểm tra lại các trường báo lỗi.')
    else:
        form = StudentForm(khoas=khoas, nganhs=nganhs)

    return render(request, 'admin/students/student_form.html', {
        'form': form,
        'khoas': khoas,
        'nganhs': nganhs,
        'student': None,
    })


@admin_required
def student_edit(request, student_id):
    from .forms import StudentForm

    khoa_resp = call_api(request, 'GET', STUDENT_SERVICE + 'khoa/')
    khoas = khoa_resp.json() if khoa_resp and khoa_resp.status_code == 200 else []

    nganh_resp = call_api(request, 'GET', STUDENT_SERVICE + 'nganh/')
    nganhs = nganh_resp.json() if nganh_resp and nganh_resp.status_code == 200 else []

    resp = call_api(request, 'GET', STUDENT_SERVICE + f'sinhvien/{student_id}/')
    if not (resp and resp.status_code == 200):
        messages.error(request, 'Không tìm thấy sinh viên')
        return redirect('student_list')
    student = resp.json()

    initial = {
        'ma_sv': student.get('ma_sv', ''),
        'ho_ten': student.get('ho_ten', ''),
        'ngay_sinh': student.get('ngay_sinh'),
        'gioi_tinh': student.get('gioi_tinh', ''),
        'email_truong': student.get('email_truong', ''),
        'email_ca_nhan': student.get('email_ca_nhan', ''),
        'so_dien_thoai': student.get('so_dien_thoai', ''),
        'khoa': str(student.get('khoa') or ''),
        'nganh': str(student.get('nganh') or ''),
        'khoa_hoc': student.get('khoa_hoc', ''),
        'nam_nhap_hoc': student.get('nam_nhap_hoc'),
        'lop': student.get('lop', ''),
        'chuong_trinh': student.get('chuong_trinh', 'DAI_TRA'),
        'he_dao_tao': student.get('he_dao_tao', 'CHINH_QUY'),
        'da_mien_cdr': student.get('da_mien_cdr', False),
        'mien_ngoai_ngu': student.get('mien_ngoai_ngu', False),
        'mien_tin_hoc': student.get('mien_tin_hoc', False),
        'ly_do_mien': student.get('ly_do_mien', ''),
        'so_qd_mien': student.get('so_qd_mien', ''),
        'khoa_id': student.get('khoa'),
        'nganh_id': student.get('nganh'),
    }

    if request.method == 'POST':
        form = StudentForm(request.POST, request.FILES, khoas=khoas, nganhs=nganhs)
        if form.is_valid():
            d = form.cleaned_data
            data = {
                'ma_sv': d['ma_sv'],
                'ho_ten': d['ho_ten'],
                'ngay_sinh': d.get('ngay_sinh').isoformat() if d.get('ngay_sinh') else None,
                'gioi_tinh': d.get('gioi_tinh') or '',
                'email_truong': d.get('email_truong') or None,
                'email_ca_nhan': d.get('email_ca_nhan') or None,
                'so_dien_thoai': d.get('so_dien_thoai') or '',
                'khoa': int(d['khoa']) if d.get('khoa') else None,
                'nganh': int(d['nganh']) if d.get('nganh') else None,
                'khoa_hoc': d.get('khoa_hoc') or '',
                'nam_nhap_hoc': d.get('nam_nhap_hoc') or None,
                'lop': d.get('lop') or '',
                'chuong_trinh': d.get('chuong_trinh') or 'DAI_TRA',
                'he_dao_tao': d.get('he_dao_tao') or 'CHINH_QUY',
                'da_mien_cdr': bool(d.get('da_mien_cdr')),
                'mien_ngoai_ngu': bool(d.get('mien_ngoai_ngu')),
                'mien_tin_hoc': bool(d.get('mien_tin_hoc')),
                'ly_do_mien': d.get('ly_do_mien') or '',
                'so_qd_mien': d.get('so_qd_mien') or '',
            }
            files = None
            if 'anh_dai_dien' in request.FILES:
                files = {'anh_dai_dien': request.FILES['anh_dai_dien']}

            r = call_api(request, 'PUT', STUDENT_SERVICE + f'sinhvien/{student_id}/', data=data, files=files)
            if r and r.status_code == 200:
                messages.success(request, 'Cập nhật thành công!')
                return redirect('student_detail', student_id=student_id)
            else:
                err = r.text[:300] if r else 'Không kết nối được service'
                messages.error(request, f'Cập nhật thất bại: {err}')
        else:
            messages.error(request, 'Vui lòng kiểm tra lại các trường báo lỗi.')
    else:
        form = StudentForm(initial=initial, khoas=khoas, nganhs=nganhs)

    return render(request, 'admin/students/student_form.html', {
        'form': form,
        'khoas': khoas,
        'nganhs': nganhs,
        'student': student,
    })
@admin_required
def student_delete(request, student_id):
    if request.method == 'POST':
        resp = call_api(request, 'DELETE', STUDENT_SERVICE + f'sinhvien/{student_id}/')
        if resp and resp.status_code == 204:
            messages.success(request, 'Xóa sinh viên thành công!')
        else:
            messages.error(request, 'Xóa thất bại!')
    return redirect('student_list')


# ========== VIEW CHO ADMIN: CÁC CHỨC NĂNG BỔ SUNG ==========


@backoffice_required
def bao_luu_diem_list(request):
    resp = call_api(request, 'GET', EXAM_SERVICE + 'baoluudiem/')
    bao_luus = resp.json() if resp and resp.status_code == 200 else []
    return render(request, 'admin/reports/bao_luu_diem_list.html', {
        'bao_luus': bao_luus,
        'tong': len(bao_luus)
    })

@backoffice_required
def export_chua_dat_chuan(request):
    resp = call_api(request, 'GET', REPORT_SERVICE + 'export-chua-dat-chuan/')
    if resp and resp.status_code == 200:
        response = HttpResponse(resp.content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="danh_sach_chua_dat_chuan.xlsx"'
        return response
    messages.error(request, 'Không thể xuất danh sách.')
    return redirect('admin_mofi_dashboard')

@admin_required
def registration_list(request):
    res = parallel_api_get(request, [TRAINING_SERVICE + 'dangky/', TRAINING_SERVICE + 'lop/'], ttl=30)
    regs = res.get(TRAINING_SERVICE + 'dangky/') or []
    lops = res.get(TRAINING_SERVICE + 'lop/') or []
    if isinstance(regs, dict):
        regs = regs.get('results', [])
    if isinstance(lops, dict):
        lops = lops.get('results', [])

    lop_filter = request.GET.get('lop', '')
    trang_thai = request.GET.get('trang_thai', 'PENDING')
    if lop_filter:
        regs = [r for r in regs if str(r.get('lop')) == lop_filter]
    so_cho_duyet = sum(1 for r in regs if r.get('trang_thai') == 'PENDING')
    if trang_thai and trang_thai != 'ALL':
        regs = [r for r in regs if r.get('trang_thai') == trang_thai]
    regs = sorted(regs, key=lambda r: r.get('ngay_dang_ky') or '', reverse=True)

    return render(request, 'admin/classes/registration_list.html', {
        'registrations': _enrich_registrations(request, regs, lops),
        'lops': lops,
        'lop_filter': lop_filter,
        'trang_thai': trang_thai,
        'so_cho_duyet': so_cho_duyet,
    })

@admin_required
def export_bang_diem(request, pk):
    dot_thi_id = pk
    try:
        resp = requests.get(EXAM_SERVICE + f'dotthi/{dot_thi_id}/export-scores/', timeout=120,
                            headers=_auth_headers(request))
    except requests.exceptions.RequestException:
        resp = None
    if resp is not None and resp.status_code == 200:
        response = HttpResponse(resp.content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = resp.headers.get('Content-Disposition') or f'attachment; filename="bang_diem_{dot_thi_id}.xlsx"'
        return response
    messages.error(request, 'Xuất file thất bại.')
    return redirect('dot_thi_detail', pk=dot_thi_id)

@admin_required
def mofi_thongbao_send_email(request, pk):
    thongbao_id = pk
    if request.method == 'POST':
        resp = call_api(request, 'POST', NOTIFICATION_SERVICE + f'thongbao/{thongbao_id}/send-email/')
        if resp and resp.status_code == 200:
            messages.success(request, 'Đã gửi email thành công.')
        else:
            messages.error(request, 'Gửi email thất bại.')
    return redirect('thongbao_list')


@admin_required
def registration_approve(request, pk):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'approve':
            data = {'trang_thai': 'DA_DUYET'}
        elif action == 'reject':
            data = {'trang_thai': 'TU_CHOI'}
        else:
            messages.error(request, 'Hành động không hợp lệ.')
            return redirect('registration_list')
        
        # Ưu tiên action /approve/ của training-service (cập nhật luôn sĩ số lớp)
        resp = call_api(request, 'POST', TRAINING_SERVICE + f'dangky/{pk}/approve/', data={'action': action})
        if not resp or resp.status_code in (404, 405):
            resp = call_api(request, 'PATCH', TRAINING_SERVICE + f'dangky/{pk}/', data=data)
        if resp and resp.status_code == 200:
            messages.success(request, 'Đã duyệt đơn đăng ký.' if action == 'approve' else 'Đã từ chối đơn đăng ký.')
        else:
            messages.error(request, 'Thao tác thất bại.')
    return redirect('registration_list')


# ========== VIEW CHO PORTAL: NỘP CHỨNG CHỈ ==========


@login_required
@require_POST
def student_delete_cert(request, cert_id):
    """Sinh viên chỉ được xoá chứng chỉ CỦA MÌNH và đang chờ duyệt (Gateway gọi service bằng token dịch vụ,
    nên phải tự kiểm tra chủ sở hữu ở đây)."""
    from .cert_views import _sinh_vien_cua
    sv = _sinh_vien_cua(request)
    r = call_api(request, 'GET', CERT_SERVICE + f'chungchi/{cert_id}/')
    cc = r.json() if r is not None and r.status_code == 200 else None
    if not sv or not cc or str(cc.get('sinh_vien_id')) != str(sv.get('id')):
        ghi_nhat_ky(request, 'denied', doi_tuong=f'chungchi:{cert_id}', chi_tiet='Xoá chứng chỉ không thuộc sinh viên')
        raise PermissionDenied('Không có quyền xoá chứng chỉ này.')
    if cc.get('trang_thai') != 'CHO':
        messages.error(request, 'Chỉ xoá được chứng chỉ đang chờ duyệt.')
        return redirect('students:nop_chung_chi')
    resp = call_api(request, 'DELETE', CERT_SERVICE + f'chungchi/{cert_id}/')
    if resp is not None and resp.status_code in (200, 204):
        messages.success(request, 'Đã xoá chứng chỉ.')
    else:
        messages.error(request, 'Xoá thất bại.')
    return redirect('students:nop_chung_chi')


@admin_required
def quick_add_diem(request, student_id):
    if request.method == 'POST':
        dot_thi_id = request.POST.get('dot_thi')
        mon_thi = request.POST.get('mon_thi')
        try:
            d1 = float(request.POST.get('diem_tp1') or 0)
            d2 = float(request.POST.get('diem_tp2') or 0)
        except ValueError:
            messages.error(request, 'Điểm không hợp lệ.')
            return redirect('student_detail', student_id=student_id)
        diem_tong = d1 + d2
        ket_qua_dat = diem_tong >= DIEM_DAT.get(mon_thi, 50)
        
        data = {
            'sinh_vien_id': student_id,
            'dot_thi': dot_thi_id,          # serializer LichSuThi dùng khoá "dot_thi"
            'mon_thi': mon_thi,
            'diem_thanh_phan_1': d1,
            'diem_thanh_phan_2': d2,
            'diem_tong': diem_tong,
            'ket_qua_dat': ket_qua_dat,
        }
        resp = call_api(request, 'POST', EXAM_SERVICE + 'lichsuthi/', data=data)
        if resp and resp.status_code in [200, 201]:
            messages.success(request, 'Đã thêm điểm thi.')
        else:
            messages.error(request, 'Thêm thất bại.')
    return redirect('student_detail', student_id=student_id)


@login_required
def cap_nhat_ho_so(request):
    if request.method == 'POST':
        username = request.user.username
        try:
            resp = requests.get(STUDENT_SERVICE + f'sinhvien/?ma_sv={username}', timeout=5, headers=_svc_headers())
            if resp.status_code == 200:
                students = resp.json()
                sinh_vien = students[0] if students else None
            else:
                sinh_vien = None
        except:
            sinh_vien = None

        if not sinh_vien:
            messages.error(request, 'Không tìm thấy sinh viên.')
            return redirect('students:dashboard')

        student_id = sinh_vien.get('id')
        data = {
            'so_dien_thoai': request.POST.get('so_dien_thoai', ''),
            'email_ca_nhan': request.POST.get('email_ca_nhan', ''),
        }
        files = None
        if 'anh_dai_dien' in request.FILES:
            files = {'anh_dai_dien': request.FILES['anh_dai_dien']}

        resp = call_api(request, 'PATCH', STUDENT_SERVICE + f'sinhvien/{student_id}/', data=data, files=files)
        if resp and resp.status_code == 200:
            messages.success(request, 'Cập nhật thông tin thành công!')
        else:
            messages.error(request, 'Cập nhật thất bại. Vui lòng thử lại.')
        return redirect('students:dashboard')
    return redirect('students:dashboard')


# =========================================================
# PROFILE VIEWS (admin + sinh viên)
# =========================================================
from users.forms import (
    UserUpdateForm,
    UserProfileForm,
    AvatarUploadForm,
    CustomPasswordChangeForm,
)
from users.models import UserActivity, UserProfile as _UserProfile


def _client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def _log_activity(request, action, description=''):
    """Ghi log hoạt động của user hiện tại."""
    try:
        if not request.user.is_authenticated:
            return
        UserActivity.objects.create(
            user=request.user,
            action=action,
            description=description[:255],
            ip_address=_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:255],
        )
    except Exception:
        pass


def _get_profile_context(request):
    """Build context chung cho trang profile."""
    user = request.user
    profile, _ = _UserProfile.objects.get_or_create(user=user)
    activities = UserActivity.objects.filter(user=user)[:30]
    return {
        'profile_user': user,
        'profile': profile,
        'activities': activities,
        'user_form': UserUpdateForm(instance=user),
        'profile_form': UserProfileForm(instance=profile),
        'password_form': CustomPasswordChangeForm(user=user),
        'avatar_form': AvatarUploadForm(instance=profile),
    }


def _redirect_target(request, default):
    """Chọn URL redirect theo 'next' (chỉ trong hệ thống) hoặc default."""
    from .security import url_an_toan
    return url_an_toan(request, request.POST.get('next'), default)


def admin_profile(request):
    """Trang profile cho ADMIN — layout DreamLMS."""
    if not request.user.is_authenticated:
        return redirect('students:dang_nhap')
    if vai_tro(request.user) not in CAN_BO:
        # Sinh viên dùng trang hồ sơ của cổng sinh viên
        return redirect('students:student_profile')
    context = _get_profile_context(request)
    return render(request, 'admin/profile/index.html', context)


def student_profile(request):
    """Trang profile cho SINH VIÊN — layout portal."""
    if not request.user.is_authenticated:
        return redirect('students:dang_nhap')
    context = _get_profile_context(request)
    return render(request, 'students/profile/index.html', context)


@require_POST
def profile_update(request):
    """POST: cập nhật thông tin User + Profile."""
    if not request.user.is_authenticated:
        return redirect('students:dang_nhap')

    profile, _ = _UserProfile.objects.get_or_create(user=request.user)
    uf = UserUpdateForm(request.POST, instance=request.user)
    pf = UserProfileForm(request.POST, instance=profile)

    if uf.is_valid() and pf.is_valid():
        uf.save()
        pf.save()
        _log_activity(request, 'update_profile', 'Cập nhật thông tin cá nhân')
        messages.success(request, 'Cập nhật thông tin thành công!')
    else:
        for form in (uf, pf):
            for field, errors in form.errors.items():
                for e in errors:
                    messages.error(request, f'{field}: {e}')

    return redirect(_redirect_target(request, 'students:dashboard'))


@require_POST
def profile_change_password(request):
    """POST: đổi mật khẩu."""
    if not request.user.is_authenticated:
        return redirect('students:dang_nhap')

    form = CustomPasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        from .security import dat_co_doi_mat_khau
        dat_co_doi_mat_khau(user, False)
        _log_activity(request, 'change_password', 'Đổi mật khẩu thành công')
        messages.success(request, 'Đổi mật khẩu thành công!')
    else:
        for field, errors in form.errors.items():
            for e in errors:
                messages.error(request, e)

    return redirect(_redirect_target(request, 'students:dashboard'))


@require_POST
def profile_upload_avatar(request):
    """POST: upload ảnh đại diện."""
    if not request.user.is_authenticated:
        return redirect('students:dang_nhap')

    profile, _ = _UserProfile.objects.get_or_create(user=request.user)
    form = AvatarUploadForm(request.POST, request.FILES, instance=profile)
    if form.is_valid():
        form.save()
        _log_activity(request, 'upload_avatar', 'Cập nhật ảnh đại diện')
        messages.success(request, 'Cập nhật ảnh đại diện thành công!')
    else:
        for field, errors in form.errors.items():
            for e in errors:
                messages.error(request, e)

    return redirect(_redirect_target(request, 'students:dashboard'))
