# -*- coding: utf-8 -*-
"""
Nộp và duyệt chứng chỉ (QĐ 1164/2021, QĐ 2323/2025, QĐ 1763/2026).

- Sinh viên nộp chứng chỉ kèm ảnh/bản scan; chỉ chọn được chứng chỉ đang được công nhận cho khóa của mình.
- Cán bộ Trung tâm XÁC THỰC (tra cứu CSDL tổ chức cấp, mã QR / chữ ký số, CSDL nhà nước, văn bản xác nhận)
  rồi mới công nhận – QĐ 1763 Điều 8. Không công nhận Home Edition; LanguageCert, OTE, VEPT theo ngày công nhận.
"""
import re
from datetime import date

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .access import admin_required
from .views import CERT_SERVICE, STUDENT_SERVICE, _cached_get_json, _svc_headers, call_api, xoa_cache_du_lieu

XAC_THUC = [
    ('TRA_CUU', 'Tra cứu CSDL / cổng thông tin của tổ chức cấp'),
    ('MA_QR', 'Kiểm tra mã xác thực, mã QR, chữ ký số'),
    ('CSDL_NN', 'Đối chiếu CSDL của cơ quan nhà nước'),
    ('VAN_BAN', 'Xác nhận bằng văn bản của tổ chức cấp'),
]
TRANG_THAI = [('CHO', 'Chờ duyệt'), ('DAT', 'Đã công nhận'), ('TU_CHOI', 'Từ chối'), ('ALL', 'Tất cả')]
TONE = {'CHO': 'warning', 'DAT': 'success', 'TU_CHOI': 'danger', 'HET_HAN': 'secondary', 'THU_HOI': 'secondary',
        'CHUA_DAT': 'danger'}


def _so_khoa(khoa_hoc):
    m = re.search(r'(\d+)', str(khoa_hoc or ''))
    return int(m.group(1)) if m else None


def _loi_api(resp, mac_dinh):
    try:
        data = resp.json()
        if isinstance(data, dict):
            parts = []
            for k, v in data.items():
                parts.append(' '.join(v) if isinstance(v, list) else str(v))
            return '; '.join(parts)[:300] or mac_dinh
    except Exception:  # noqa: BLE001
        pass
    return mac_dinh


def _du_lieu_chung_chi(request, sinh_vien_id, trang_thai='CHO'):
    p = request.POST
    so = (p.get('so_chung_chi') or p.get('so_hieu') or '').strip()
    data = {
        'sinh_vien_id': sinh_vien_id,
        'danh_muc_id': p.get('danh_muc_id'),
        'so_chung_chi': so,
        'ngay_cap': p.get('ngay_cap'),
        'trang_thai': trang_thai,
        'hinh_thuc_thi': p.get('hinh_thuc_thi', '')[:50],
    }
    if p.get('ngay_het_han'):
        data['ngay_het_han'] = p['ngay_het_han']
    if (p.get('diem_so') or '').strip():
        data['diem_so'] = p['diem_so'].replace(',', '.').strip()
    f = request.FILES.get('file_minh_chung')
    files = {'file_minh_chung': (f.name, f.read(), f.content_type)} if f else None
    return data, files


def _loi_file(request):
    """Kiểm tra nhanh file minh chứng trước khi gửi (Certificate Service kiểm tra lại cả nội dung)."""
    import os
    f = request.FILES.get('file_minh_chung')
    if not f:
        return ''
    if os.path.splitext(f.name)[1].lower() not in ('.jpg', '.jpeg', '.png', '.webp', '.pdf'):
        return 'Chỉ nhận ảnh JPG, PNG, WEBP hoặc file PDF.'
    if f.size > 10 * 1024 * 1024:
        return 'File tối đa 10 MB.'
    return ''


def _danh_muc(khoa=None):
    url = CERT_SERVICE + 'danhmuc/?is_active=true' + (f'&khoa={khoa}' if khoa else '')
    ds = _cached_get_json(url, ttl=300) or []
    for d in ds:
        d['ghi_chu_cong_nhan'] = f"cấp từ {date.fromisoformat(d['cong_nhan_tu']):%d/%m/%Y}" if d.get('cong_nhan_tu') else ''
    return ds


def _sinh_vien_cua(request):
    ds = _cached_get_json(STUDENT_SERVICE + f'sinhvien/?ma_sv={request.user.username}', ttl=120) or []
    if isinstance(ds, dict):
        ds = ds.get('results', [])
    return ds[0] if ds else None


# ---------------------------------------------------------------- CỔNG SINH VIÊN
@login_required
def nop_chung_chi(request):
    sv = _sinh_vien_cua(request)
    if not sv:
        messages.error(request, 'Tài khoản chưa gắn hồ sơ sinh viên.')
        return redirect('students:dashboard')
    nop_online = getattr(settings, 'SV_NOP_CHUNG_CHI_ONLINE', False)
    if request.method == 'POST' and not nop_online:
        messages.info(request, 'Chứng chỉ được nộp trực tiếp tại Trung tâm (đơn đề nghị + bản gốc chứng chỉ). '
                               'Khi có danh sách đã được duyệt, chứng chỉ sẽ hiện trên trang của bạn.')
        return redirect('students:nop_chung_chi')
    if request.method == 'POST':
        loi = _loi_file(request)
        if loi:
            messages.error(request, loi)
            return redirect('students:nop_chung_chi')
        data, files = _du_lieu_chung_chi(request, sv['id'])
        if not data['so_chung_chi'] or not data['danh_muc_id'] or not data['ngay_cap'] or not files:
            messages.error(request, 'Vui lòng chọn loại chứng chỉ, nhập số hiệu, ngày cấp và tải ảnh/bản scan chứng chỉ.')
            return redirect('students:nop_chung_chi')
        try:
            resp = requests.post(CERT_SERVICE + 'chungchi/', data=data, files=files, headers=_svc_headers(), timeout=30)
        except requests.RequestException:
            resp = None
        if resp is not None and resp.status_code in (200, 201):
            messages.success(request, 'Đã nộp chứng chỉ. Trung tâm sẽ xác thực với tổ chức cấp trước khi công nhận.')
            return redirect('students:nop_chung_chi')
        msg = _loi_api(resp, 'Nộp chứng chỉ thất bại.') if resp is not None else 'Không kết nối được hệ thống chứng chỉ.'
        if 'so_chung_chi' in msg or 'unique' in msg.lower() or 'already exists' in msg.lower():
            msg = 'Số hiệu chứng chỉ này đã được nộp trước đó.'
        messages.error(request, msg)
        return redirect('students:nop_chung_chi')

    try:
        r = requests.get(CERT_SERVICE + 'chungchi/', params={'sinh_vien_id': sv['id']}, headers=_svc_headers(), timeout=10)
        da_nop = [c for c in (r.json() if r.status_code == 200 else []) if str(c.get('sinh_vien_id')) == str(sv['id'])]
    except requests.RequestException:
        da_nop = []
    for c in da_nop:
        c['tone'] = TONE.get(c.get('trang_thai'), 'secondary')
    return render(request, 'students/nop_chung_chi.html', {
        'danh_muc_cc': _danh_muc(_so_khoa(sv.get('khoa_hoc'))) if nop_online else [], 'da_nop': da_nop, 'sinh_vien': sv,
        'nop_online': nop_online,
    })


@login_required
def quick_add_cert_portal(request):
    return nop_chung_chi(request)


@login_required
def cert_file_sv(request, pk):
    sv = _sinh_vien_cua(request)
    try:
        r = requests.get(f'{CERT_SERVICE}chungchi/{pk}/', headers=_svc_headers(), timeout=10)
    except requests.RequestException:
        raise Http404
    if not sv or r.status_code != 200 or str(r.json().get('sinh_vien_id')) != str(sv['id']):
        raise Http404
    f = requests.get(f'{CERT_SERVICE}chungchi/{pk}/file/', headers=_svc_headers(), timeout=30)
    return _proxy(f)


def _proxy(resp):
    from .security import tra_file_an_toan
    return tra_file_an_toan(resp, inline_ok=True)


# ---------------------------------------------------------------- QUẢN TRỊ
def _canh_bao(c, sv):
    """Các điểm cán bộ cần lưu ý khi duyệt."""
    out = []
    dm = c.get('danh_muc') or {}
    if 'home' in (c.get('hinh_thuc_thi') or '').lower():
        out.append('Thi tại nhà (Home Edition) – không được công nhận')
    if dm.get('cong_nhan_tu') and c.get('ngay_cap') and c['ngay_cap'] < dm['cong_nhan_tu']:
        out.append(f"Chỉ công nhận chứng chỉ cấp từ {date.fromisoformat(dm['cong_nhan_tu']):%d/%m/%Y}")
    k = _so_khoa((sv or {}).get('khoa_hoc'))
    if k and dm.get('khoa_den') and k > dm['khoa_den']:
        out.append(f"Chỉ áp dụng đến K{dm['khoa_den']} (SV {sv.get('khoa_hoc')})")
    if k and dm.get('khoa_tu') and k < dm['khoa_tu']:
        out.append(f"Chỉ áp dụng từ K{dm['khoa_tu']}")
    if dm.get('is_active') is False:
        out.append('Loại chứng chỉ không còn được công nhận')
    if c.get('ngay_cap') and not c.get('ngay_het_han') and not dm.get('vo_thoi_han'):
        try:
            cap = date.fromisoformat(c['ngay_cap'])
            if (date.today() - cap).days > 365 * 5:
                out.append('Đã quá 60 tháng kể từ ngày cấp (QĐ 2323)')
        except ValueError:
            pass
    if c.get('ngay_het_han'):
        try:
            if date.fromisoformat(c['ngay_het_han']) < date.today():
                out.append('Chứng chỉ đã hết hạn')
        except ValueError:
            pass
    return out


@admin_required
def cert_list(request):
    trang_thai = request.GET.get('trang_thai', 'CHO')
    params = {} if trang_thai == 'ALL' else {'trang_thai': trang_thai}
    resp = call_api(request, 'GET', CERT_SERVICE + 'chungchi/', params=params)
    certs = resp.json() if resp is not None and resp.status_code == 200 else []
    if isinstance(certs, dict):
        certs = certs.get('results', [])
    ids = sorted({c.get('sinh_vien_id') for c in certs if c.get('sinh_vien_id')})
    sv_map = {}
    if ids:
        r = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/', params={'ids': ','.join(map(str, ids[:2000]))})
        for s in (r.json() if r is not None and r.status_code == 200 else []):
            sv_map[s['id']] = s
    q = (request.GET.get('q') or '').strip().lower()
    out = []
    for c in certs:
        sv = sv_map.get(c.get('sinh_vien_id')) or {}
        if q and q not in f"{sv.get('ma_sv', '')} {sv.get('ho_ten', '')} {c.get('so_chung_chi', '')}".lower():
            continue
        c['sv'] = sv
        c['tone'] = TONE.get(c.get('trang_thai'), 'secondary')
        c['canh_bao'] = _canh_bao(c, sv)
        out.append(c)
    dem = {}
    for code, _ in TRANG_THAI[:3]:
        r = call_api(request, 'GET', CERT_SERVICE + 'chungchi/', params={'trang_thai': code})
        dem[code] = len(r.json()) if r is not None and r.status_code == 200 else 0
    return render(request, 'admin/certificates/cert_list.html', {
        'certs': out, 'trang_thai': trang_thai, 'trang_thai_choices': TRANG_THAI, 'dem': dem,
        'xac_thuc_choices': XAC_THUC, 'q': request.GET.get('q', ''),
    })


@admin_required
@require_POST
def verify_certificate(request, pk):
    action = request.POST.get('action')
    ghi_chu = request.POST.get('ghi_chu', '').strip()
    from .security import url_an_toan
    back = url_an_toan(request, request.POST.get('next'), reverse('cert_list'))
    if action == 'approve':
        hinh_thuc = request.POST.get('hinh_thuc_xac_thuc', '')
        if hinh_thuc not in dict(XAC_THUC):
            messages.error(request, 'Chọn hình thức xác thực trước khi công nhận (QĐ 1763 Điều 8).')
            return redirect(back)
        data = {'trang_thai': 'DAT', 'hinh_thuc_xac_thuc': hinh_thuc, 'ma_tra_cuu': request.POST.get('ma_tra_cuu', '')[:300],
                'nguoi_xac_thuc': request.user.get_full_name() or request.user.username, 'ghi_chu_xac_minh': ghi_chu}
        if (request.POST.get('diem_so') or '').strip():
            data['diem_so'] = request.POST['diem_so'].replace(',', '.')
        resp = call_api(request, 'PATCH', CERT_SERVICE + f'chungchi/{pk}/', data=data)
        ok_msg = 'Đã xác thực và công nhận chứng chỉ.'
    elif action == 'reject':
        if not ghi_chu:
            messages.error(request, 'Vui lòng ghi lý do từ chối để sinh viên biết.')
            return redirect(back)
        resp = call_api(request, 'PATCH', CERT_SERVICE + f'chungchi/{pk}/',
                        data={'trang_thai': 'TU_CHOI', 'ghi_chu_xac_minh': ghi_chu,
                              'nguoi_xac_thuc': request.user.get_full_name() or request.user.username})
        ok_msg = 'Đã từ chối chứng chỉ.'
    elif action == 'delete':
        resp = call_api(request, 'DELETE', CERT_SERVICE + f'chungchi/{pk}/')
        ok_msg = 'Đã xoá chứng chỉ.'
    else:
        messages.error(request, 'Hành động không hợp lệ.')
        return redirect(back)
    if resp is not None and resp.status_code in (200, 201, 204):
        xoa_cache_du_lieu()                 # Tổng quan sinh viên, phân loại thấy ngay chứng chỉ vừa xét
        messages.success(request, ok_msg)
    else:
        messages.error(request, _loi_api(resp, 'Thao tác thất bại.') if resp is not None else 'Không kết nối được hệ thống chứng chỉ.')
    return redirect(back)


@admin_required
def cert_file(request, pk):
    return _proxy(call_api(request, 'GET', CERT_SERVICE + f'chungchi/{pk}/file/'))


@admin_required
@require_POST
def quick_add_chung_chi(request, student_id):
    """Cán bộ nhập chứng chỉ cho SV (vd SV nộp bản giấy). Có thể xác thực và công nhận ngay."""
    hinh_thuc = request.POST.get('hinh_thuc_xac_thuc', '')
    trang_thai = 'DAT' if hinh_thuc in dict(XAC_THUC) else 'CHO'
    data, files = _du_lieu_chung_chi(request, student_id, trang_thai)
    if trang_thai == 'DAT':
        data.update(hinh_thuc_xac_thuc=hinh_thuc, ma_tra_cuu=request.POST.get('ma_tra_cuu', ''),
                    nguoi_xac_thuc=request.user.get_full_name() or request.user.username)
    resp = call_api(request, 'POST', CERT_SERVICE + 'chungchi/', data=data, files=files) if files else \
        call_api(request, 'POST', CERT_SERVICE + 'chungchi/', data=data)
    if resp is not None and resp.status_code in (200, 201):
        xoa_cache_du_lieu()
        messages.success(request, 'Đã thêm chứng chỉ' + (' và công nhận.' if trang_thai == 'DAT' else ' (chờ xác thực).'))
    else:
        messages.error(request, _loi_api(resp, 'Thêm chứng chỉ thất bại.') if resp is not None else 'Không kết nối được.')
    return redirect(reverse('student_detail', args=[student_id]) + '#cdr')
