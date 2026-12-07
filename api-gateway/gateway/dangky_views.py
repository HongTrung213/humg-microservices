# -*- coding: utf-8 -*-
"""Đăng ký lớp Trình độ ngoại ngữ (TĐNN) theo đợt – giao diện trên Gateway, dữ liệu ở training-service (/api/dangky/).

Cán bộ Trung tâm (admin, staff): tạo đợt + TKB -> tải danh sách SV đã đóng tiền (kèm Nhóm ban đầu) -> mở đăng ký
-> theo dõi sĩ số, đổi lớp hộ, sửa sĩ số / lịch -> xuất danh sách lớp theo mẫu DanhsachTATC.
Sinh viên: BẮT BUỘC đăng nhập cổng; MSSV lấy từ tài khoản đăng nhập (không cho nhập tay) rồi đối chiếu danh sách đợt.
Sĩ số được cập nhật bằng cách hỏi lại vài giây một lần (không cần WebSocket / Redis).
"""
import requests
from django.contrib import messages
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
    return render(request, 'admin/dangky/dot_list.html', {'dots': dots, 'dem': dem, 'form': request.POST})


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
    return render(request, 'admin/dangky/dot_detail.html', {
        'd': d, 'c': _gan_nhan(d['campaign']), 'groups': _gan_nhom(d['groups']), 'students': d['students'],
        'stats': d['stats'], 'week': d['week'], 'editable': d['editable'], 'is_open': d['is_open'],
        'cal_admin': True})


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


@admin_required
@require_POST
def dk_sv_edit(request, did, sid):
    data = {k: request.POST.get(k, '') for k in ('student_code', 'full_name', 'date_of_birth', 'gender',
                                                  'administrative_class', 'hl', 'note')}
    _bao(request, call_api(request, 'PATCH', DK + f'dot/{did}/sinh-vien/{sid}/', data=data))
    return _ve_chi_tiet(did, 'sinh-vien')


@admin_required
@require_POST
def dk_sv_delete(request, did, sid):
    _bao(request, call_api(request, 'DELETE', DK + f'dot/{did}/sinh-vien/{sid}/'), ok=(200, 204))
    return _ve_chi_tiet(did, 'sinh-vien')


@admin_required
@require_POST
def dk_doi_nhom(request, did, sid):
    _bao(request, call_api(request, 'POST', DK + f'dot/{did}/sinh-vien/{sid}/doi-nhom/',
                           data={'group_id': request.POST.get('group_id')}))
    return _ve_chi_tiet(did, 'nhom')


@admin_required
@require_POST
def dk_nhom_si_so(request, did, gid):
    _bao(request, call_api(request, 'PATCH', DK + f'dot/{did}/nhom/{gid}/', data={'capacity': request.POST.get('capacity')}))
    return _ve_chi_tiet(did, 'nhom')


def _du_lieu_lich(request):
    return {k: request.POST.get(k, '') for k in ('day_of_week', 'start_period', 'number_of_periods', 'room',
                                                 'start_date', 'end_date')}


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
    return _tai_xuong(call_api(request, 'GET', DK + f'dot/{did}/xuat/'))


@admin_required
def dk_xuat_nhom(request, did, gid):
    return _tai_xuong(call_api(request, 'GET', DK + f'dot/{did}/nhom/{gid}/xuat/'))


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
        messages.info(request, 'Trang đăng ký lớp TĐNN dành cho tài khoản sinh viên. Cán bộ quản lý đợt tại trang quản trị.')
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
        'week': d['week'], 'is_open': d['is_open'], 'cal_admin': False,
        'nhom_cua_toi': next((g for g in d['groups'] if g['id'] == d['student'].get('group_id')), None)})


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
