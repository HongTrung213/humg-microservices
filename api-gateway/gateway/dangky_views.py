# -*- coding: utf-8 -*-
"""Đăng ký lớp theo đợt (TATC / TĐNN / phân lớp bồi dưỡng CĐR, bản V15) – giao diện trên Gateway, dữ liệu ở training-service
(/api/dangky/).

Cán bộ Trung tâm (admin, staff): tạo đợt + TKB -> tải danh sách SV đã đóng tiền (kèm Nhóm ban đầu) -> mở đăng ký
-> theo dõi sĩ số, đổi lớp hộ, sửa sĩ số / lịch -> xuất danh sách lớp theo mẫu DanhsachTATC.
Sinh viên: BẮT BUỘC đăng nhập cổng; MSSV lấy từ tài khoản đăng nhập (không cho nhập tay) rồi đối chiếu danh sách đợt.
Sĩ số được cập nhật bằng cách hỏi lại vài giây một lần (không cần WebSocket / Redis).
"""
import json

import requests
from django.contrib import messages
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .access import admin_required, vai_tro
from .views import TRAINING_SERVICE, _svc_headers, call_api

DK = TRAINING_SERVICE + 'dangky/'
TRANG_THAI_TONE = {'DRAFT': 'secondary', 'SCHEDULED': 'warning', 'OPEN': 'success', 'CLOSED': 'danger'}
TRANG_THAI_NHOM = {'active': 'success', 'upcoming': 'info', 'ended': 'secondary', 'unknown': 'secondary'}


def _json(resp, mac_dinh=None):
    try:
        return resp.json()
    except (ValueError, AttributeError):
        return mac_dinh


def _bao(request, resp, ok=(200, 201)):
    """Hiện thông báo của training-service; trả True nếu thành công."""
    data = _json(resp, {}) if resp is not None else {}
    if resp is not None and resp.status_code in ok:
        if isinstance(data, dict) and data.get('message'):
            messages.success(request, data['message'])
        return True
    if resp is None:
        messages.error(request, 'Không kết nối được training-service (cổng 8002). Kiểm tra cửa sổ service đã chạy chưa.')
    elif isinstance(data, dict) and data.get('detail'):
        messages.error(request, data['detail'])
    else:
        messages.error(request, f'Thao tác thất bại (mã {resp.status_code}).')
    return False


def _tep(request, key):
    f = request.FILES.get(key)
    return {key if key != 'tep' else 'file': (f.name, f, f.content_type or 'application/octet-stream')} if f else None


def _ve_chi_tiet(did, anchor=''):
    return redirect(reverse('dk_dot_detail', args=[did]) + (f'#{anchor}' if anchor else ''))


def _gan_nhan(c):
    c['tone'] = TRANG_THAI_TONE.get(c.get('status'), 'secondary')
    return c


def _gan_nhom(groups):
    for g in groups:
        g['tone'] = TRANG_THAI_NHOM.get(g.get('study_status'), 'secondary')
    return groups


def _ngay(v):
    from datetime import date
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _thoi_diem(v):
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    t = parse_datetime(str(v)) if v else None
    return timezone.localtime(t) if t and timezone.is_aware(t) else t


def _tai_xuong(resp):
    if resp is None or resp.status_code != 200:
        raise Http404('Không xuất được danh sách')
    out = HttpResponse(resp.content, content_type=resp.headers.get('Content-Type', 'application/octet-stream'))
    out['Content-Disposition'] = resp.headers.get('Content-Disposition', 'attachment; filename="danh-sach.xlsx"')
    out['X-Content-Type-Options'] = 'nosniff'
    return out


# ================================================================ CÁN BỘ
@admin_required
def dk_dot_list(request):
    if request.method == 'POST':
        f = request.FILES.get('timetable_file')
        if not f:
            messages.error(request, 'Bước 1 cần file thời khoá biểu (.xls / .xlsx).')
        else:
            data = {k: request.POST.get(k, '') for k in ('name', 'semester', 'academic_year', 'start_at', 'end_at')}
            resp = call_api(request, 'POST', DK + 'dot/', data=data,
                            files={'timetable_file': (f.name, f, f.content_type or 'application/octet-stream')})
            if _bao(request, resp):
                return redirect('dk_buoc_2', did=_json(resp, {}).get('id'))
    resp = call_api(request, 'GET', DK + 'dot/')
    dots = [_gan_nhan(c) for c in (_json(resp, []) if resp is not None and resp.status_code == 200 else [])]
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Không lấy được danh sách đợt từ training-service.')
    dem = {k: sum(1 for c in dots if c['status'] == k) for k in TRANG_THAI_TONE}
    from .danh_muc_views import hoc_ky_cho_form
    return render(request, 'admin/dangky/dot_list.html', {'dots': dots, 'dem': dem, 'form': request.POST,
                                                          'hoc_kys': hoc_ky_cho_form(request)})


@admin_required
def dk_buoc_2(request, did):
    if request.method == 'POST':
        files = _tep(request, 'tep')
        if not files:
            messages.error(request, 'Chọn file danh sách sinh viên đã đóng tiền (DanhsachTATC…).')
        elif _bao(request, call_api(request, 'POST', DK + f'dot/{did}/import-sinh-vien/', files=files)):
            return _ve_chi_tiet(did)
    resp = call_api(request, 'GET', DK + f'dot/{did}/')
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Không tìm thấy đợt đăng ký.')
        return redirect('dk_dot_list')
    d = _json(resp, {})
    if d['campaign']['status'] == 'OPEN':
        messages.error(request, 'Đợt đang mở, không chạy lại bước thiết lập được.')
        return _ve_chi_tiet(did)
    return render(request, 'admin/dangky/buoc_2.html', {'d': d, 'c': _gan_nhan(d['campaign']), 'groups': _gan_nhom(d['groups'])})


LOC_SV = [('all', 'Tất cả'), ('registered', 'Đã có nhóm'), ('unregistered', 'Chưa có nhóm'),
          ('deferred', 'Bảo lưu đợt sau'), ('pending', 'Đề xuất chờ duyệt')]
CO_TRANG = (10, 25, 50, 100)


def _loc_sinh_vien(request, d):
    """Lọc + phân trang danh sách sinh viên của đợt (V15): trạng thái, hình thức, nhóm, tìm kiếm, 10/25/50/100 dòng."""
    g = request.GET
    loc = list(LOC_SV) + ([('missing', 'Thiếu SĐT')] if d['campaign'].get('mode_based') else [])
    status = g.get('status') if g.get('status') in dict(loc) else 'all'
    mode = g.get('mode', '')
    nhom = g.get('group', '')
    q = ' '.join(g.get('q', '').split())[:100].lower()
    size = next((n for n in CO_TRANG if str(n) == g.get('size')), 25)
    rows = d['students']
    if status == 'missing':
        rows = [s for s in rows if not s.get('phone')]
    elif status == 'registered':
        rows = [s for s in rows if s.get('group_id')]
    elif status == 'unregistered':      # V17: sinh viên đã duyệt bảo lưu không tính là "chưa có nhóm"
        rows = [s for s in rows if not s.get('group_id') and not s.get('deferred')]
    elif status == 'deferred':
        rows = [s for s in rows if s.get('deferred')]
    elif status == 'pending':
        rows = [s for s in rows if s.get('pending_request')]
    if mode:
        rows = [s for s in rows if s.get('learning_mode') == mode]
    if nhom:
        rows = [s for s in rows if str(s.get('group_id')) == nhom]
    if q:
        rows = [s for s in rows if q in ' '.join(str(s.get(k) or '') for k in (
            'student_code', 'full_name', 'administrative_class', 'cohort', 'phone', 'learning_mode_label')).lower()]
    trang = Paginator(rows, size).get_page(g.get('page'))
    trang.links = list(trang.paginator.get_elided_page_range(trang.number, on_each_side=1, on_ends=1))
    giu = {k: v for k, v in g.items() if k in ('q', 'status', 'mode', 'group', 'size') and v}
    return {'trang': trang, 'loc': loc, 'loc_status': status, 'loc_mode': mode, 'loc_group': nhom,
            'loc_q': g.get('q', ''), 'co_trang': CO_TRANG, 'size': size, 'giu': giu,
            'giu_qs': '&'.join(f'{k}={requests.utils.quote(str(v))}' for k, v in giu.items()),
            'tong_loc': len(rows)}


@admin_required
def dk_dot_detail(request, did):
    if request.method == 'POST':           # sửa thông tin đợt
        data = {k: request.POST.get(k, '') for k in ('name', 'semester', 'academic_year', 'start_at', 'end_at')}
        _bao(request, call_api(request, 'PATCH', DK + f'dot/{did}/', data=data))
        return _ve_chi_tiet(did)
    params = {'tuan': request.GET['tuan']} if request.GET.get('tuan') else None
    resp = call_api(request, 'GET', DK + f'dot/{did}/', params=params)
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Không tìm thấy đợt đăng ký hoặc training-service chưa chạy.')
        return redirect('dk_dot_list')
    d = _json(resp, {})
    groups = _gan_nhom(d['groups'])
    for g in groups:
        g.setdefault('active', True)
        g['learning_mode'] = g.get('learning_mode') or ''
    for g in groups:      # nhóm được chuyển tới: cùng hình thức, đang hoạt động
        g['targets'] = [t for t in groups if t['active'] and t['learning_mode'] == g['learning_mode']]
    theo_mode = {}
    for g in groups:
        if g['active']:
            theo_mode.setdefault(g['learning_mode'], []).append(g)
    ctx = {'d': d, 'c': _gan_nhan(d['campaign']), 'groups': groups, 'students': d['students'],
           'stats': d['stats'], 'week': d['week'], 'editable': d['editable'], 'is_open': d['is_open'],
           'cal_admin': True, 'modes': d.get('modes') or [], 'nhom_theo_mode': theo_mode,
           'mode_based': d['campaign'].get('mode_based'), 'xong': d['campaign'].get('phan_lop_xong'),
           'nhom_json': json.dumps({str(k): [{'id': g['id'], 'code': g['group_code'], 'registered': g['registered'],
                                               'capacity': g['capacity']} for g in v] for k, v in theo_mode.items()}),
           'holiday_ranges': d.get('holiday_ranges') or []}
    from .danh_muc_views import hoc_ky_cho_form
    ctx['hoc_kys'] = hoc_ky_cho_form(request)
    ctx.update(_loc_sinh_vien(request, d))
    return render(request, 'admin/dangky/dot_detail.html', ctx)


def _post_tep(request, did, duong_dan, anchor):
    files = _tep(request, 'tep')
    if not files:
        messages.error(request, 'Chọn file Excel trước khi import.')
    else:
        _bao(request, call_api(request, 'POST', DK + f'dot/{did}/{duong_dan}/', files=files))
    return _ve_chi_tiet(did, anchor)


@admin_required
@require_POST
def dk_import_sv(request, did):
    return _post_tep(request, did, 'import-sinh-vien', 'sinh-vien')


@admin_required
@require_POST
def dk_import_tkb(request, did):
    return _post_tep(request, did, 'import-tkb', 'nhom')


@admin_required
@require_POST
def dk_mo_dong(request, did):
    _bao(request, call_api(request, 'POST', DK + f'dot/{did}/mo-dong/', data={}))
    return _ve_chi_tiet(did)


@admin_required
@require_POST
def dk_dot_delete(request, did):
    if _bao(request, call_api(request, 'DELETE', DK + f'dot/{did}/'), ok=(200, 204)):
        return redirect('dk_dot_list')
    return _ve_chi_tiet(did)


def _ve_danh_sach(request, did):
    """Quay lại tab Sinh viên, giữ bộ lọc / trang đang xem (chỉ các tham số đã biết, không chuyển hướng tự do)."""
    giu = {k: request.POST.get('_' + k) for k in ('q', 'status', 'mode', 'group', 'size', 'page') if request.POST.get('_' + k)}
    qs = '&'.join(f'{k}={requests.utils.quote(str(v))}' for k, v in giu.items())
    return redirect(reverse('dk_dot_detail', args=[did]) + (f'?{qs}' if qs else '') + '#sinh-vien')


@admin_required
@require_POST
def dk_sv_edit(request, did, sid):
    # V18: form gọn không còn Phái, Mã lớp, HL, Ghi chú – chỉ gửi ô có trong form để giữ nguyên dữ liệu cũ của các cột đó.
    data = {k: request.POST.get(k, '') for k in ('student_code', 'full_name', 'date_of_birth', 'gender',
                                                  'administrative_class', 'hl', 'note', 'phone', 'learning_mode',
                                                  'cohort', 'tuition', 'deferral', 'release') if k in request.POST}
    _bao(request, call_api(request, 'PATCH', DK + f'dot/{did}/sinh-vien/{sid}/', data=data))
    return _ve_danh_sach(request, did)


@admin_required
@require_POST
def dk_sv_them(request, did):
    data = {k: request.POST.get(k, '') for k in ('student_code', 'full_name', 'phone', 'learning_mode', 'date_of_birth',
                                                  'group_id', 'cohort', 'administrative_class', 'note')}
    resp = call_api(request, 'POST', DK + f'dot/{did}/sinh-vien/', data=data)
    if _bao(request, resp):
        code = (_json(resp, {}) or {}).get('student_code', '')
        return redirect(reverse('dk_dot_detail', args=[did]) + f'?q={code}#sinh-vien')
    return _ve_danh_sach(request, did)


@admin_required
@require_POST
def dk_go_nhom(request, did, sid):
    if request.POST.get('confirm') != 'yes':
        messages.warning(request, 'Cần xác nhận trước khi gỡ sinh viên khỏi nhóm.')
    else:
        _bao(request, call_api(request, 'POST', DK + f'dot/{did}/sinh-vien/{sid}/go-nhom/',
                               data={'group_id': request.POST.get('group_id', '')}))
    if request.POST.get('tu') == 'nhom':
        return _ve_chi_tiet(did, 'nhom')
    return _ve_danh_sach(request, did)


@admin_required
def dk_nhom_editor(request, did, gid=None):
    """Cửa sổ "Sửa nhóm và lịch" (V15): GET lấy dữ liệu nhóm, POST lưu. Trả JSON cho trang."""
    path = DK + (f'dot/{did}/nhom/{gid}/editor/' if gid else f'dot/{did}/nhom-moi/')
    if request.method == 'GET':
        resp = call_api(request, 'GET', path)
    elif request.method == 'POST':
        data = {k: request.POST.get(k, '') for k in ('action', 'version', 'group_code', 'subject_name', 'subject_code',
                                                      'capacity', 'active', 'learning_mode', 'lessons',
                                                      'confirm_delete', 'confirm_schedule')}
        resp = call_api(request, 'POST', path, data=data)
    else:
        return JsonResponse({'detail': 'Phương thức không hỗ trợ.'}, status=405)
    if resp is None:
        return JsonResponse({'detail': 'Không kết nối được training-service.'}, status=502)
    data = _json(resp, {}) or {}
    if request.method == 'POST' and resp.status_code == 200 and data.get('message'):
        messages.success(request, data['message'])
    return JsonResponse(data, status=resp.status_code)


@admin_required
@require_POST
def dk_ket_thuc(request, did):
    _bao(request, call_api(request, 'POST', DK + f'dot/{did}/ket-thuc-phan-lop/', data={}))
    return _ve_chi_tiet(did)


@admin_required
@require_POST
def dk_sv_delete(request, did, sid):
    _bao(request, call_api(request, 'DELETE', DK + f'dot/{did}/sinh-vien/{sid}/'), ok=(200, 204))
    return _ve_danh_sach(request, did)


@admin_required
@require_POST
def dk_doi_nhom(request, did, sid):
    _bao(request, call_api(request, 'POST', DK + f'dot/{did}/sinh-vien/{sid}/doi-nhom/',
                           data={'group_id': request.POST.get('group_id')}))
    if request.POST.get('tu') == 'sinh-vien':
        return _ve_danh_sach(request, did)
    return _ve_chi_tiet(did, 'nhom')


@admin_required
@require_POST
def dk_nhom_si_so(request, did, gid):
    _bao(request, call_api(request, 'PATCH', DK + f'dot/{did}/nhom/{gid}/', data={'capacity': request.POST.get('capacity')}))
    return _ve_chi_tiet(did, 'nhom')


def _du_lieu_lich(request):
    return {k: request.POST.get(k, '') for k in ('day_of_week', 'start_period', 'number_of_periods', 'room',
                                                 'time_label', 'start_date', 'end_date')}


@admin_required
@require_POST
def dk_lich_them(request, did, gid):
    _bao(request, call_api(request, 'POST', DK + f'dot/{did}/nhom/{gid}/lich/', data=_du_lieu_lich(request)))
    return _ve_chi_tiet(did, 'nhom')


@admin_required
@require_POST
def dk_lich_sua(request, did, gid, lid):
    _bao(request, call_api(request, 'PATCH', DK + f'dot/{did}/nhom/{gid}/lich/{lid}/', data=_du_lieu_lich(request)))
    return _ve_chi_tiet(did, 'nhom')


@admin_required
@require_POST
def dk_lich_xoa(request, did, gid, lid):
    _bao(request, call_api(request, 'DELETE', DK + f'dot/{did}/nhom/{gid}/lich/{lid}/'), ok=(200, 204))
    return _ve_chi_tiet(did, 'nhom')


@admin_required
def dk_xuat(request, did):
    params = {'mau': 'cu'} if request.GET.get('mau') == 'cu' else None      # mặc định: mẫu DS điểm danh (V17)
    return _tai_xuong(call_api(request, 'GET', DK + f'dot/{did}/xuat/', params=params))


@admin_required
def dk_xuat_nhom(request, did, gid):
    params = {'mau': 'cu'} if request.GET.get('mau') == 'cu' else None
    return _tai_xuong(call_api(request, 'GET', DK + f'dot/{did}/nhom/{gid}/xuat/', params=params))


# ---------------------------------------------------------------- V16: ngày nghỉ chung của Trung tâm
@admin_required
def dk_ngay_nghi(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        hid = request.POST.get('id') or ''
        data = {k: request.POST.get(k, '') for k in ('name', 'start_date', 'end_date', 'note', 'version')}
        if action == 'delete' and hid.isdigit():
            _bao(request, call_api(request, 'DELETE', DK + f'ngay-nghi/{hid}/',
                                   params={'version': data['version']}))
        elif hid.isdigit():
            _bao(request, call_api(request, 'PATCH', DK + f'ngay-nghi/{hid}/', data=data))
        else:
            data['nguoi_tao'] = request.user.username
            _bao(request, call_api(request, 'POST', DK + 'ngay-nghi/', data=data))
        return redirect('dk_ngay_nghi')
    resp = call_api(request, 'GET', DK + 'ngay-nghi/')
    d = _json(resp, {}) if resp is not None and resp.status_code == 200 else {}
    if not d:
        messages.error(request, 'Không tải được danh sách ngày nghỉ (training-service).')
    items = d.get('items', [])
    for h in items:
        h['start'], h['end'] = _ngay(h.get('start_date')), _ngay(h.get('end_date'))
    sap = [h for h in items if h.get('state') != 'past']
    thong_ke = {'sap_toi': len(sap), 'dang_nghi': sum(1 for h in sap if h.get('state') == 'now'),
                'buoi_nghi': sum(h.get('lesson_count') or 0 for h in sap), 'da_qua': len(items) - len(sap)}
    return render(request, 'admin/dangky/ngay_nghi.html', {
        'items': items, 'thong_ke': thong_ke, 'max_days': d.get('max_days', 90), 'goi_y_ten': d.get('goi_y_ten', []),
        'day_choices': (1, 2, 3, 5, 7, 9)})


# ---------------------------------------------------------------- V17: đề xuất của sinh viên
@admin_required
def dk_de_xuat(request, did):
    status = request.GET.get('status') or 'PENDING'
    resp = call_api(request, 'GET', DK + f'dot/{did}/de-xuat/', params={'status': status})
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Không tải được đề xuất của đợt này.')
        return _ve_chi_tiet(did)
    d = _json(resp, {})
    for r in d.get('items', []):
        r['gui_luc'], r['duyet_luc'] = _thoi_diem(r.get('created_at')), _thoi_diem(r.get('decided_at'))
    trang = Paginator(d.get('items', []), 25).get_page(request.GET.get('page'))
    trang.links = list(trang.paginator.get_elided_page_range(trang.number, on_each_side=1, on_ends=1))
    return render(request, 'admin/dangky/de_xuat.html', {
        'c': _gan_nhan(d['campaign']), 'trang': trang, 'filters': d.get('filters', []),
        'selected': d.get('selected'), 'pending_count': d.get('pending_count', 0), 'is_open': d.get('is_open')})


@admin_required
@require_POST
def dk_de_xuat_duyet(request, did, rid):
    data = {'action': request.POST.get('action', ''), 'decision_note': request.POST.get('decision_note', ''),
            'nguoi_duyet': request.user.username}
    _bao(request, call_api(request, 'POST', DK + f'dot/{did}/de-xuat/{rid}/', data=data))
    status = request.POST.get('_status') if request.POST.get('_status') in (
        'PENDING', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'REVOKED', 'DEFERRED', 'ALL') else 'PENDING'
    return redirect(reverse('dk_de_xuat', args=[did]) + f'?status={status}')


@admin_required
def dk_si_so(request, did):
    resp = call_api(request, 'GET', DK + f'dot/{did}/si-so/')
    return JsonResponse(_json(resp, {}) if resp is not None and resp.status_code == 200 else {'loi': True},
                        status=200 if resp is not None and resp.status_code == 200 else 502)


# ================================================================ SINH VIÊN (bắt buộc đăng nhập)
def _ma_sv(request):
    return request.user.username.strip()


def _chi_sinh_vien(request):
    if vai_tro(request.user) != 'student':
        messages.info(request, 'Trang đăng ký lớp theo đợt dành cho tài khoản sinh viên. Cán bộ quản lý đợt tại trang quản trị.')
        return redirect('dk_dot_list' if vai_tro(request.user) in ('admin', 'staff') else 'students:home')
    return None


def _goi_sv(method, path, **kw):
    try:
        fn = requests.get if method == 'GET' else requests.post
        return fn(DK + path, headers=_svc_headers(), timeout=15, **kw)
    except requests.RequestException:
        return None


@login_required
def sv_dk_list(request):
    chan = _chi_sinh_vien(request)
    if chan:
        return chan
    resp = _goi_sv('GET', f'sv/{_ma_sv(request)}/dot/')
    dots = [_gan_nhan(c) for c in (_json(resp, []) if resp is not None and resp.status_code == 200 else [])]
    if resp is None:
        messages.error(request, 'Hệ thống đăng ký lớp đang bận, vui lòng thử lại sau ít phút.')
    dang_mo = [c for c in dots if c.get('is_open')]
    if len(dang_mo) == 1 and len(dots) == 1:
        return redirect('students:dk_dot', did=dang_mo[0]['id'])
    return render(request, 'students/dangky_list.html', {'dots': dots})


@login_required
def sv_dk_dot(request, did):
    chan = _chi_sinh_vien(request)
    if chan:
        return chan
    params = {'tuan': request.GET['tuan']} if request.GET.get('tuan') else None
    resp = _goi_sv('GET', f'sv/{_ma_sv(request)}/dot/{did}/', params=params)
    if resp is None:
        messages.error(request, 'Hệ thống đăng ký lớp đang bận, vui lòng thử lại sau ít phút.')
        return redirect('students:dk_list')
    if resp.status_code != 200:
        messages.error(request, (_json(resp, {}) or {}).get('detail') or 'Không mở được đợt đăng ký.')
        return redirect('students:dk_list')
    d = _json(resp, {})
    ds = set(request.session.get('dk_dot_ok') or [])
    ds.add(did)
    request.session['dk_dot_ok'] = sorted(ds)[-20:]      # được phép xem sĩ số (polling) của đợt này
    return render(request, 'students/dangky_dot.html', {
        'd': d, 'c': _gan_nhan(d['campaign']), 'groups': _gan_nhom(d['groups']), 'sv': d['student'],
        'week': d['week'], 'is_open': d['is_open'], 'cal_admin': False, 'mode_based': d['campaign'].get('mode_based'),
        'nhom_cua_toi': next((g for g in d['groups'] if g['id'] == d['student'].get('group_id')), None),
        'change_request': d.get('change_request'), 'deferred': d.get('deferred'),
        'other_mode': d.get('other_mode'), 'other_mode_label': d.get('other_mode_label')})


@login_required
@require_POST
def sv_dk_de_xuat(request, did):
    """V17: sinh viên gửi / rút đề xuất đổi hình thức học hoặc bảo lưu đợt sau. MSSV lấy từ tài khoản đăng nhập."""
    chan = _chi_sinh_vien(request)
    if chan:
        return chan
    if request.POST.get('action') == 'withdraw':
        body = {'action': 'withdraw', 'request_id': request.POST.get('request_id', '')}
    else:
        body = {'kind': request.POST.get('kind', ''), 'reason': request.POST.get('reason', '')[:600]}
    resp = _goi_sv('POST', f'sv/{_ma_sv(request)}/dot/{did}/de-xuat/', json=body)
    data = _json(resp, {}) if resp is not None else {}
    if resp is not None and resp.status_code in (200, 201):
        messages.success(request, data.get('message'))
    else:
        messages.error(request, data.get('detail') if isinstance(data, dict) and data.get('detail')
                       else 'Không gửi được đề xuất, vui lòng thử lại.')
    return redirect(reverse('students:dk_dot', args=[did]) + '#de-xuat')


@login_required
@require_POST
def sv_dk_chon(request, did):
    chan = _chi_sinh_vien(request)
    if chan:
        return chan
    resp = _goi_sv('POST', f'sv/{_ma_sv(request)}/dot/{did}/chon-nhom/', json={'group_id': request.POST.get('group_id')})
    data = _json(resp, {}) if resp is not None else {}
    if resp is not None and resp.status_code == 200:
        (messages.info if data.get('action') == 'same' else messages.success)(request, data.get('message'))
    else:
        messages.error(request, data.get('detail') if isinstance(data, dict) and data.get('detail')
                       else 'Không lưu được nguyện vọng, vui lòng thử lại.')
    return redirect('students:dk_dot', did=did)


@login_required
def sv_dk_si_so(request, did):
    if did not in (request.session.get('dk_dot_ok') or []):
        return JsonResponse({'loi': True}, status=403)
    resp = _goi_sv('GET', f'dot/{did}/si-so/')
    if resp is None or resp.status_code != 200:
        return JsonResponse({'loi': True}, status=502)
    d = _json(resp, {})
    return JsonResponse({'groups': d.get('groups', []), 'status': d.get('status'), 'at': d.get('at')})
