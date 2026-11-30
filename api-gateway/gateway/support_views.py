# -*- coding: utf-8 -*-
"""Yêu cầu hỗ trợ: sinh viên gửi / theo dõi ở cổng SV, cán bộ Trung tâm tiếp nhận – trả lời ở trang quản trị."""
import requests
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from .access import admin_required, vai_tro, CAN_BO
from .views import NOTIFICATION_SERVICE, STUDENT_SERVICE, _cached_get_json, _svc_headers, call_api

API = NOTIFICATION_SERVICE + 'yeucau/'
LOAI = [
    ('CHUNG_CHI', 'Nộp / duyệt chứng chỉ'), ('DIEM_THI', 'Điểm thi, phúc khảo'), ('LICH_THI', 'Lịch thi, đăng ký thi'),
    ('MIEN_CDR', 'Xét miễn chuẩn đầu ra'), ('BAO_LUU', 'Bảo lưu kết quả'), ('LOP_BOI_DUONG', 'Lớp bồi dưỡng'),
    ('TAI_KHOAN', 'Tài khoản, thông tin cá nhân'), ('KHAC', 'Khác'),
]
TRANG_THAI = [('MOI', 'Mới gửi'), ('DANG_XU_LY', 'Đang xử lý'), ('DA_TRA_LOI', 'Đã trả lời'), ('DONG', 'Đã đóng')]
TONE = {'MOI': 'warning', 'DANG_XU_LY': 'info', 'DA_TRA_LOI': 'success', 'DONG': 'secondary'}


def _sinh_vien_cua(request):
    data = _cached_get_json(STUDENT_SERVICE + f'sinhvien/?ma_sv={request.user.username}', ttl=120)
    if isinstance(data, dict):
        data = data.get('results', [])
    return data[0] if data else None


def _svc(method, url, **kw):
    try:
        return requests.request(method, url, headers=_svc_headers(), timeout=30, **kw)
    except requests.RequestException:
        return None


def _files(request):
    f = request.FILES.get('tep_dinh_kem')
    return {'tep_dinh_kem': (f.name, f.read(), f.content_type)} if f else None


def _proxy_file(resp):
    if resp is None or resp.status_code != 200:
        raise Http404
    out = HttpResponse(resp.content, content_type=resp.headers.get('Content-Type', 'application/octet-stream'))
    out['Content-Disposition'] = resp.headers.get('Content-Disposition', 'attachment')
    return out


# ---------------------------------------------------------------- CỔNG SINH VIÊN
@login_required
def yeu_cau_ho_tro(request):
    sv = _sinh_vien_cua(request)
    if not sv:
        messages.warning(request, 'Tài khoản chưa gắn hồ sơ sinh viên nên chưa gửi được yêu cầu.')
        return redirect('students:dashboard')
    if request.method == 'POST':
        tieu_de, noi_dung = request.POST.get('tieu_de', '').strip(), request.POST.get('noi_dung', '').strip()
        if not tieu_de or not noi_dung:
            messages.error(request, 'Vui lòng nhập tiêu đề và nội dung.')
        else:
            resp = _svc('POST', API, data={
                'sinh_vien_id': sv['id'], 'ma_sv': sv['ma_sv'], 'ho_ten': sv.get('ho_ten', ''),
                'email': sv.get('email_truong') or sv.get('email_ca_nhan') or '',
                'loai': request.POST.get('loai') or 'KHAC', 'tieu_de': tieu_de[:200], 'noi_dung': noi_dung,
            }, files=_files(request))
            if resp is not None and resp.status_code == 201:
                messages.success(request, f"Đã gửi yêu cầu #{resp.json()['id']}. Trung tâm sẽ phản hồi tại đây và qua email.")
                return redirect('students:yeu_cau_ho_tro')
            err = resp.json().get('error') if resp is not None and resp.headers.get('Content-Type', '').startswith('application/json') else ''
            messages.error(request, err or 'Gửi yêu cầu thất bại, vui lòng thử lại.')
    resp = _svc('GET', API, params={'sinh_vien_id': sv['id']})
    ds = resp.json() if resp is not None and resp.status_code == 200 else []
    ds = [y for y in ds if str(y.get('sinh_vien_id')) == str(sv['id'])]
    for y in ds:
        y['tone'] = TONE.get(y.get('trang_thai'), 'secondary')
    return render(request, 'students/yeu_cau.html', {'ds': ds, 'loai_choices': LOAI, 'sinh_vien': sv,
                                                     'loai_chon': request.GET.get('loai', '')})


def _yeu_cau_cua_sv(request, pk):
    sv = _sinh_vien_cua(request)
    resp = _svc('GET', f'{API}{pk}/')
    if not sv or resp is None or resp.status_code != 200 or str(resp.json().get('sinh_vien_id')) != str(sv['id']):
        raise Http404
    return sv, resp.json()


@login_required
def yeu_cau_chi_tiet_sv(request, pk):
    sv, yc = _yeu_cau_cua_sv(request, pk)
    if request.method == 'POST':
        if request.POST.get('action') == 'dong':
            _svc('PATCH', f'{API}{pk}/', json={'trang_thai': 'DONG'})
            messages.success(request, 'Đã đóng yêu cầu.')
        elif request.POST.get('noi_dung', '').strip():
            r = _svc('POST', f'{API}{pk}/phan-hoi/', data={'noi_dung': request.POST['noi_dung'], 'la_sinh_vien': '1',
                                                           'nguoi_gui': sv.get('ho_ten', '')}, files=_files(request))
            ok = r is not None and r.status_code == 201
            (messages.success if ok else messages.error)(request, 'Đã gửi.' if ok else 'Gửi thất bại.')
        return redirect('students:yeu_cau_chi_tiet', pk=pk)
    yc['tone'] = TONE.get(yc.get('trang_thai'), 'secondary')
    return render(request, 'students/yeu_cau_chi_tiet.html', {'yc': yc, 'sinh_vien': sv})


@login_required
def yeu_cau_tep_sv(request, pk, ph_id=None):
    _yeu_cau_cua_sv(request, pk)
    if ph_id:
        r = _svc('GET', f'{API}{pk}/')
        if not any(str(p['id']) == str(ph_id) for p in r.json().get('phan_hoi', [])):
            raise Http404
        return _proxy_file(_svc('GET', f'{API}phan-hoi-tep/{ph_id}/'))
    return _proxy_file(_svc('GET', f'{API}{pk}/tep/'))


# ---------------------------------------------------------------- QUẢN TRỊ
@admin_required
def yeu_cau_list(request):
    params = {k: request.GET.get(k) for k in ('trang_thai', 'loai', 'q') if request.GET.get(k)}
    resp = call_api(request, 'GET', API, params=params)
    ds = resp.json() if resp is not None and resp.status_code == 200 else []
    for y in ds:
        y['tone'] = TONE.get(y.get('trang_thai'), 'secondary')
    tk = call_api(request, 'GET', API + 'thong-ke/')
    tk = tk.json() if tk is not None and tk.status_code == 200 else {}
    return render(request, 'admin/support/yeu_cau_list.html', {
        'ds': ds, 'tk': tk, 'loai_choices': LOAI, 'trang_thai_choices': TRANG_THAI,
        'loc': {k: request.GET.get(k, '') for k in ('trang_thai', 'loai', 'q')},
    })


@admin_required
def yeu_cau_chi_tiet(request, pk):
    if request.method == 'POST':
        if request.POST.get('noi_dung', '').strip():
            data = {'noi_dung': request.POST['noi_dung'], 'nguoi_gui': request.user.get_full_name() or request.user.username,
                    'trang_thai': request.POST.get('trang_thai') or 'DA_TRA_LOI',
                    'gui_email': '1' if request.POST.get('gui_email') == 'on' else ''}
            f = request.FILES.get('tep_dinh_kem')
            files = {'tep_dinh_kem': (f.name, f.read(), f.content_type)} if f else None
            r = call_api(request, 'POST', f'{API}{pk}/phan-hoi/', data=data, files=files) if files else \
                call_api(request, 'POST', f'{API}{pk}/phan-hoi/', data=data)
            ok = r is not None and r.status_code == 201
            (messages.success if ok else messages.error)(request, 'Đã trả lời sinh viên.' if ok else 'Gửi trả lời thất bại.')
        elif request.POST.get('trang_thai'):
            call_api(request, 'PATCH', f'{API}{pk}/', data={'trang_thai': request.POST['trang_thai'],
                                                         'nguoi_xu_ly': request.user.username})
            messages.success(request, 'Đã cập nhật trạng thái.')
        return redirect('yeu_cau_chi_tiet', pk=pk)
    r = call_api(request, 'GET', f'{API}{pk}/')
    if r is None or r.status_code != 200:
        raise Http404
    yc = r.json()
    yc['tone'] = TONE.get(yc.get('trang_thai'), 'secondary')
    return render(request, 'admin/support/yeu_cau_chi_tiet.html', {'yc': yc, 'trang_thai_choices': TRANG_THAI})


@admin_required
def yeu_cau_tep(request, pk, ph_id=None):
    url = f'{API}phan-hoi-tep/{ph_id}/' if ph_id else f'{API}{pk}/tep/'
    return _proxy_file(call_api(request, 'GET', url))
