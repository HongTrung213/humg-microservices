# -*- coding: utf-8 -*-
"""
Trang quản trị: chuẩn đầu ra (tiêu chí, phân loại, cảnh báo sớm, báo cáo, xét điều kiện tốt nghiệp),
ý kiến tư vấn, nhật ký hệ thống.

Mọi số liệu CĐR lấy từ bộ máy rà soát ở Student Service (bulk-cdr-status / cdr/thong-ke)
qua token của người dùng -> phạm vi khoa / lớp được service tự áp dụng.
"""
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .access import (admin_required, backoffice_required, superadmin_required, vai_tro, QUAN_TRI, TU_VAN, XET_CDR,
                     MO_KHOA_XET)
from .views import (call_api, STUDENT_SERVICE, REPORT_SERVICE, NOTIFICATION_SERVICE, _cached_get_json)

MUC_DO_LABEL = {'HIGH': ('Cao', 'danger'), 'MEDIUM': ('Trung bình', 'warning'), 'LOW': ('Thấp', 'info')}
NHOM_LABEL = {'DAT': ('Đã đạt', 'success'), 'CHUA_DAT': ('Đã thi, chưa đạt', 'danger'), 'CHUA_THI': ('Chưa thi', 'warning')}
TT_TONE = {'DAT': 'success', 'MIEN': 'info', 'KHONG_YEU_CAU': 'secondary', 'HET_HAN': 'warning',
           'CHUA_DAT': 'danger', 'CHUA_THI': 'secondary'}
CHUONG_TRINH = [('DAI_TRA', 'Đại trà'), ('CLC', 'Chất lượng cao'), ('TIEN_TIEN', 'Tiên tiến')]
LOAI_NGANH = [('THUONG', 'Ngành thông thường'), ('NGON_NGU_ANH', 'Ngôn ngữ Anh'), ('NGON_NGU_TRUNG', 'Ngôn ngữ Trung Quốc')]
LOC_SV = ('khoa_id', 'nganh_id', 'khoa_hoc', 'lop', 'chuong_trinh', 'search', 'nhom', 'muc_do',
          'trang_thai_nn', 'trang_thai_th', 'nam_cuoi', 'nguy_co', 'dat_chuan', 'moc', 'ngay_xet', 'mon')
# CĐR Ngoại ngữ và CĐR Tin học là HAI chuẩn xét riêng: mọi màn hình chọn một chuẩn (?mon=nn|th), không gộp "đạt cả hai"
MON_CHOICES = [('nn', 'CĐR Ngoại ngữ'), ('th', 'CĐR Tin học')]
TEN_MON = dict(MON_CHOICES)


def _mon(request):
    m = (request.POST.get('mon') or request.GET.get('mon') or '').lower()
    return m if m in TEN_MON else 'nn'


def _qs_bo(request, *bo):
    q = request.GET.copy()
    for k in ('page',) + bo:
        q.pop(k, None)
    return q.urlencode()


def _ctx_mon(request, mon):
    return {'mon': mon, 'ten_mon': TEN_MON[mon], 'mon_choices': MON_CHOICES, 'qs_mon': _qs_bo(request, 'mon', 'nhom', 'loai')}
MOC_CHOICES = [('DA_KL', 'Xét nhận đồ án / khóa luận'), ('TOT_NGHIEP', 'Xét công nhận tốt nghiệp')]


def _json(request, url, params=None, default=None):
    resp = call_api(request, 'GET', url, params=params)
    if resp is not None and resp.status_code == 200:
        try:
            return resp.json()
        except ValueError:
            pass
    return default


def _rows(request, mon=None, **extra):
    params = {k: request.GET.get(k) for k in LOC_SV if request.GET.get(k)}
    for k, v in extra.items():                   # giá trị rỗng = bỏ điều kiện đó
        if v in (None, ''):
            params.pop(k, None)
        else:
            params[k] = v
    if mon:
        params['mon'] = mon
    data = _json(request, STUDENT_SERVICE + 'sinhvien/bulk-cdr-status/', params, {}) or {}
    request._canh_bao_nguon = data.get('canh_bao_nguon') if isinstance(data, dict) else None
    return _trang_tri(data.get('results', []) if isinstance(data, dict) else [], mon or 'nn')


def _trang_tri(rows, mon='nn'):
    """Nhãn của dòng theo CHUẨN đang xem (mon): nhóm, nguy cơ, lý do, trạng thái của riêng chuẩn đó."""
    for r in rows:
        r['tone_nn'] = TT_TONE.get(r.get('trang_thai_nn'), 'secondary')
        r['tone_th'] = TT_TONE.get(r.get('trang_thai_th'), 'secondary')
        r['ten_chuong_trinh'] = dict(CHUONG_TRINH).get(r.get('chuong_trinh'), '')
        r['nhom_mon'] = r.get(f'nhom_{mon}') or r.get('nhom')
        r['nguy_co_mon'] = r.get(f'nguy_co_{mon}', r.get('nguy_co'))
        r['muc_do_mon'] = r.get(f'muc_do_{mon}', r.get('muc_do'))
        r['ly_do_mon'] = r.get(f'ly_do_{mon}', r.get('ly_do_nguy_co')) or []
        r['dat_mon'] = r.get(f'dat_{mon}')
        r['muc_do_label'], r['muc_do_tone'] = MUC_DO_LABEL.get(r['muc_do_mon'], ('', 'secondary'))
        r['nhom_label'], r['nhom_tone'] = NHOM_LABEL.get(r['nhom_mon'], ('', 'secondary'))
    return rows


def _bo_loc(request):
    khoas = _cached_get_json(STUDENT_SERVICE + 'khoa/', ttl=300) or []
    nganhs = _cached_get_json(STUDENT_SERVICE + 'nganh/', ttl=300) or []
    tk = _json(request, STUDENT_SERVICE + 'cdr/thong-ke/', {'nhom_theo': 'khoa_hoc'}, {}) or {}
    khoa_hocs = [g['nhom'] for g in tk.get('nhom', []) if g.get('nhom') and g['nhom'] != 'Chưa xác định']
    dm = _cached_get_json(STUDENT_SERVICE + 'khoa-hoc/', ttl=300) or []       # danh mục Khóa học (đang đào tạo)
    khoa_hocs = list(set(khoa_hocs) | {k['ma'] for k in dm if isinstance(k, dict) and k.get('is_active')})
    return {
        'khoas': khoas if isinstance(khoas, list) else [],
        'nganhs': nganhs if isinstance(nganhs, list) else [],
        'khoa_hocs': sorted(khoa_hocs, key=lambda k: (len(k), k), reverse=True),
        'loc': {k: request.GET.get(k, '') for k in LOC_SV},
        'chuong_trinh_choices': CHUONG_TRINH,
        'canh_bao_nguon': getattr(request, '_canh_bao_nguon', None),
    }


def _page(request, rows, per_page=50):
    page = Paginator(rows, per_page).get_page(request.GET.get('page'))
    q = request.GET.copy()
    q.pop('page', None)
    return page, q.urlencode()


# ====================================================================== TIÊU CHÍ CĐR
@backoffice_required
def tieu_chi_list(request):
    if request.method == 'POST':
        if vai_tro(request.user) not in QUAN_TRI:
            messages.error(request, 'Chỉ cán bộ Trung tâm được sửa tiêu chí.')
            return redirect('tieu_chi_list')
        action = request.POST.get('action', 'save')
        pk = request.POST.get('id')
        if action == 'delete' and pk:
            resp = call_api(request, 'DELETE', STUDENT_SERVICE + f'tieu-chi/{pk}/')
            ok = resp is not None and resp.status_code in (200, 204)
            (messages.success if ok else messages.error)(request, 'Đã xóa tiêu chí.' if ok else 'Xóa thất bại.')
            return redirect('tieu_chi_list')
        data = {
            'ten': request.POST.get('ten', '').strip(),
            'chuong_trinh': request.POST.get('chuong_trinh', ''),
            'loai_nganh': request.POST.get('loai_nganh', ''),
            'nganh': request.POST.get('nganh') or None,
            'khoa_tu': request.POST.get('khoa_tu') or None,
            'khoa_den': request.POST.get('khoa_den') or None,
            'bac_ngoai_ngu': request.POST.get('bac_ngoai_ngu') or 3,
            'bac_ngoai_ngu_moc_dakl': request.POST.get('bac_ngoai_ngu_moc_dakl') or None,
            'tinh_ky_thi_trung_tam': request.POST.get('tinh_ky_thi_trung_tam') == 'on',
            'chi_chung_chi_tien_tien': request.POST.get('chi_chung_chi_tien_tien') == 'on',
            'yeu_cau_tin_hoc': request.POST.get('yeu_cau_tin_hoc') == 'on',
            'hieu_luc_thang': request.POST.get('hieu_luc_thang') or 60,
            'ghi_chu': request.POST.get('ghi_chu', ''),
            'is_active': request.POST.get('is_active') == 'on',
        }
        if not data['ten']:
            messages.error(request, 'Vui lòng nhập tên tiêu chí.')
            return redirect('tieu_chi_list')
        if pk:
            resp = call_api(request, 'PUT', STUDENT_SERVICE + f'tieu-chi/{pk}/', data=data)
        else:
            resp = call_api(request, 'POST', STUDENT_SERVICE + 'tieu-chi/', data=data)
        if resp is not None and resp.status_code in (200, 201):
            messages.success(request, 'Đã lưu tiêu chí chuẩn đầu ra.')
        else:
            messages.error(request, f'Lưu thất bại: {getattr(resp, "text", "")[:200]}')
        return redirect('tieu_chi_list')

    tieu_chi = _json(request, STUDENT_SERVICE + 'tieu-chi/', default=[]) or []
    nganhs = _cached_get_json(STUDENT_SERVICE + 'nganh/', ttl=300) or []
    return render(request, 'admin/system/tieu_chi_list.html', {
        'tieu_chi_list': tieu_chi, 'tong': len(tieu_chi), 'nganhs': nganhs,
        'chuong_trinh_choices': CHUONG_TRINH, 'loai_nganh_choices': LOAI_NGANH,
        'chuong_trinh_map': dict(CHUONG_TRINH), 'loai_nganh_map': dict(LOAI_NGANH),
    })


# ====================================================================== PHÂN LOẠI
@backoffice_required
def phan_loai_sinh_vien(request):
    """Phân loại theo MỘT chuẩn (tab CĐR Ngoại ngữ / CĐR Tin học): đã đạt, đã thi chưa đạt, chưa thi."""
    mon = _mon(request)
    nhom = request.GET.get('nhom', '')
    rows = _rows(request, mon, nhom='')                         # đếm trên toàn bộ, lọc nhóm sau
    tk = {n: sum(r['nhom_mon'] == n for r in rows) for n in ('DAT', 'CHUA_DAT', 'CHUA_THI')}
    tk['nguy_co'] = sum(bool(r['nguy_co_mon']) for r in rows)
    tong = len(rows)
    if nhom:
        rows = [r for r in rows if r['nhom_mon'] == nhom]
    page, qs = _page(request, rows)
    ctx = {'page': page, 'qs': qs, 'tong': tong, 'tk': tk, 'nhom_label': NHOM_LABEL,
           'qs_nhom': _qs_bo(request, 'nhom'),
           'giu_lai': {k: request.GET[k] for k in ('nhom', 'mon') if request.GET.get(k)}}
    ctx.update(_ctx_mon(request, mon))
    ctx.update(_bo_loc(request))
    return render(request, 'admin/reports/phan_loai_sv.html', ctx)


# ====================================================================== CẢNH BÁO SỚM
@backoffice_required
def danh_sach_canh_bao(request):
    """Sinh viên có nguy cơ chậm tiến độ của MỘT chuẩn (CĐR Ngoại ngữ / CĐR Tin học)."""
    mon = _mon(request)
    rows = _rows(request, mon, nguy_co='true')
    loai = request.GET.get('loai', '')
    if loai == 'nam_cuoi':
        rows = [r for r in rows if r['nam_cuoi'] and not r['dat_mon']]
    elif loai == 'truot':
        rows = [r for r in rows if any('Trượt' in x for x in r['ly_do_mon'])]
    elif loai == 'chua_thi':
        rows = [r for r in rows if any('chưa thi' in x for x in r['ly_do_mon'])]
    elif loai == 'het_han':
        rows = [r for r in rows if any('hết hạn' in x for x in r['ly_do_mon'])]
    tk = {m: sum(r['muc_do_mon'] == m for r in rows) for m in ('HIGH', 'MEDIUM', 'LOW')}
    page, qs = _page(request, rows)
    cfg = _json(request, STUDENT_SERVICE + 'cdr/canh-bao/cau-hinh/', default={}) or {}
    ctx = {'page': page, 'qs': qs, 'tong': len(rows), 'tk': tk, 'loai': loai, 'cfg': cfg,
           'co_the_gui': vai_tro(request.user) in QUAN_TRI,
           'giu_lai': {k: request.GET[k] for k in ('loai', 'muc_do', 'mon') if request.GET.get(k)}}
    ctx.update(_ctx_mon(request, mon))
    ctx.update(_bo_loc(request))
    return render(request, 'admin/reports/danh_sach_canh_bao.html', ctx)


DOI_TUONG = [                                   # áp cho chuẩn đang chọn (?mon=nn|th)
    ('nguy_co', 'Tất cả SV có nguy cơ', {'nguy_co': 'true'}),
    ('HIGH', 'Nguy cơ cao (năm cuối chưa đạt, kết quả hết hạn)', {'nguy_co': 'true', 'muc_do': 'HIGH'}),
    ('MEDIUM', 'Nguy cơ trung bình (trượt nhiều lần, sắp hết hạn)', {'nguy_co': 'true', 'muc_do': 'MEDIUM'}),
    ('LOW', 'Nguy cơ thấp (đến năm cần thi nhưng chưa thi)', {'nguy_co': 'true', 'muc_do': 'LOW'}),
    ('chua_dat', 'Tất cả SV chưa đạt', {'dat_chuan': 'false'}),
    ('nam_cuoi', 'Năm cuối chưa đạt', {'nam_cuoi': 'true', 'dat_chuan': 'false'}),
]


def _theo_mon(rows, mon):
    """Lý do, mức độ gửi đi là của chuẩn đang chọn (biến {ly_do} trong nội dung cảnh báo)."""
    for r in rows:
        r['ly_do_nguy_co'] = r.get(f'ly_do_{mon}') or [f"{TEN_MON[mon]}: {r.get(f'trang_thai_{mon}_label') or ''}"]
        r['muc_do'] = r.get(f'muc_do_{mon}') or r.get('muc_do') or ''
        r['mon_canh_bao'] = TEN_MON[mon]
    return rows


def _doi_tuong_rows(request, key, extra, mon):
    spec = next((d for d in DOI_TUONG if d[0] == key), DOI_TUONG[0])[2]
    params = dict(spec, mon=mon)
    params.update({k: v for k, v in extra.items() if v})
    data = _json(request, STUDENT_SERVICE + 'sinhvien/bulk-cdr-status/', params, {}) or {}
    rows = data.get('results', []) if isinstance(data, dict) else []
    request._canh_bao_nguon = data.get('canh_bao_nguon') if isinstance(data, dict) else None
    return _theo_mon(rows, mon)


@admin_required
def gui_canh_bao(request):
    cfg = _json(request, STUDENT_SERVICE + 'cdr/canh-bao/cau-hinh/', default={}) or {}
    pham_vi = {k: request.POST.get(k) or request.GET.get(k) or '' for k in ('khoa_id', 'khoa_hoc', 'lop')}
    mon = _mon(request)
    if request.method == 'POST':
        key = request.POST.get('doi_tuong') or 'nguy_co'
        ids = [x for x in request.POST.getlist('ids') if x.strip().isdigit()]
        if ids:
            data = _json(request, STUDENT_SERVICE + 'sinhvien/bulk-cdr-status/', {'ids': ','.join(ids)}, {}) or {}
            rows = _theo_mon(data.get('results', []), mon)
            request._canh_bao_nguon = data.get('canh_bao_nguon')
        else:
            rows = _doi_tuong_rows(request, key, pham_vi, mon)
        if getattr(request, '_canh_bao_nguon', None):
            messages.error(request, 'Chưa gửi cảnh báo: không lấy được dữ liệu từ ' + ', '.join(request._canh_bao_nguon)
                           + '. Thiếu dữ liệu thì SV đã đạt cũng bị coi là chưa thi – thử lại khi service hoạt động.')
            return redirect(request.get_full_path())
        noi_dung = request.POST.get('noi_dung', '').strip()
        if not rows or not noi_dung:
            messages.error(request, 'Không có sinh viên phù hợp hoặc chưa nhập nội dung.')
            return redirect(request.get_full_path())
        payload = {
            'students': rows, 'tieu_de': request.POST.get('tieu_de') or f"{cfg.get('tieu_de_email', '')} – {TEN_MON[mon]}".strip(' –'),
            'noi_dung': noi_dung, 'gui_email': request.POST.get('gui_email') == 'on',
            'dedupe_days': int(request.POST.get('dedupe_days') or 0), 'nguoi_gui': request.user.username,
        }
        resp = call_api(request, 'POST', NOTIFICATION_SERVICE + 'canhbao/gui-hang-loat/', data=payload)
        if resp is not None and resp.status_code in (200, 201):
            r = resp.json()
            messages.success(request, f"Đã tạo {r['created']} cảnh báo"
                             + (f", bỏ qua {r['skipped']} SV vừa được cảnh báo" if r.get('skipped') else '')
                             + ('. Email đang được gửi nền.' if payload['gui_email'] else '.'))
            return redirect(reverse('canh_bao_lich_su') + f"?dot_gui={r['dot_gui']}")
        messages.error(request, 'Gửi cảnh báo thất bại (Notification Service không phản hồi).')
        return redirect(reverse('gui_canh_bao') + f'?mon={mon}')

    key = request.GET.get('doi_tuong', 'nguy_co')
    ids = [x for x in request.GET.get('ids', '').split(',') if x.strip().isdigit()]
    if ids:
        data = _json(request, STUDENT_SERVICE + 'sinhvien/bulk-cdr-status/', {'ids': ','.join(ids)}, {}) or {}
        preview = _theo_mon(data.get('results', []), mon)
    else:
        preview = _doi_tuong_rows(request, key, pham_vi, mon)
    ctx = {
        'cfg': cfg, 'doi_tuong_choices': [(d[0], d[1]) for d in DOI_TUONG], 'doi_tuong': key,
        'so_luong': len(preview), 'preview': preview[:10], 'ids': ','.join(ids), 'ids_list': ids, 'pham_vi': pham_vi,
        'bien': ['{ho_ten}', '{ma_sv}', '{lop}', '{khoa_hoc}', '{khoa}', '{ly_do}', '{ngoai_ngu}', '{cntt}'],
    }
    ctx.update(_ctx_mon(request, mon))
    ctx['qs_mon'] = _qs_bo(request, 'mon')
    ctx.update(_bo_loc(request))
    return render(request, 'admin/reports/gui_canh_bao.html', ctx)


@backoffice_required
def canh_bao_cau_hinh(request):
    if request.method == 'POST':
        if vai_tro(request.user) not in QUAN_TRI:
            messages.error(request, 'Chỉ cán bộ Trung tâm được thay đổi cấu hình cảnh báo.')
            return redirect('canh_bao_cau_hinh')
        data = {
            'nam_thu_canh_bao': request.POST.get('nam_thu_canh_bao') or 3,
            'so_lan_truot': request.POST.get('so_lan_truot') or 2,
            'thang_sap_het_han': request.POST.get('thang_sap_het_han') or 6,
            'canh_bao_nam_cuoi': request.POST.get('canh_bao_nam_cuoi') == 'on',
            'tu_dong_gui': request.POST.get('tu_dong_gui') == 'on',
            'chu_ky_ngay': request.POST.get('chu_ky_ngay') or 7,
            'tieu_de_email': request.POST.get('tieu_de_email', ''),
            'noi_dung_email': request.POST.get('noi_dung_email', ''),
        }
        resp = call_api(request, 'PATCH', STUDENT_SERVICE + 'cdr/canh-bao/cau-hinh/', data=data)
        ok = resp is not None and resp.status_code == 200
        (messages.success if ok else messages.error)(request, 'Đã lưu cấu hình cảnh báo.' if ok else 'Lưu thất bại.')
        return redirect('canh_bao_cau_hinh')
    cfg = _json(request, STUDENT_SERVICE + 'cdr/canh-bao/cau-hinh/', default={}) or {}
    return render(request, 'admin/reports/canh_bao_cau_hinh.html', {
        'cfg': cfg, 'co_the_sua': vai_tro(request.user) in QUAN_TRI,
        'bien': ['{ho_ten}', '{ma_sv}', '{lop}', '{khoa_hoc}', '{khoa}', '{ly_do}', '{ngoai_ngu}', '{cntt}'],
    })


@backoffice_required
def canh_bao_lich_su(request):
    dot = request.GET.get('dot_gui', '')
    chi_tiet = []
    if dot:
        chi_tiet = _json(request, NOTIFICATION_SERVICE + 'canhbao/', {'dot_gui': dot}, []) or []
    lich_su = _json(request, NOTIFICATION_SERVICE + 'canhbao/lich-su/', default=[]) or []
    return render(request, 'admin/reports/canh_bao_lich_su.html', {
        'lich_su': lich_su, 'dot_gui': dot, 'chi_tiet': chi_tiet, 'muc_do_label': MUC_DO_LABEL,
    })


# ====================================================================== BÁO CÁO
NHOM_THEO = [('khoa', 'Khoa'), ('nganh', 'Ngành'), ('khoa_hoc', 'Khóa'), ('lop', 'Lớp'), ('chuong_trinh', 'Chương trình')]


@backoffice_required
def bao_cao_cdr(request):
    nhom_theo = request.GET.get('nhom_theo', 'khoa')
    params = {k: request.GET.get(k) for k in LOC_SV if request.GET.get(k)}
    params['nhom_theo'] = nhom_theo
    mon = _mon(request)
    params.pop('mon', None)
    data = _json(request, STUDENT_SERVICE + 'cdr/thong-ke/', params, {}) or {}

    def theo_mon(g):                              # số liệu của riêng chuẩn đang xem
        g = dict(g or {})
        g['v'] = {k: g.get(f'{k}_{mon}', 0) for k in ('dat', 'ti_le', 'chua_dat', 'chua_thi', 'nguy_co', 'nam_cuoi_chua_dat')}
        return g
    ctx = {'tong': theo_mon(data.get('tong')), 'nhom': [theo_mon(g) for g in data.get('nhom') or []],
           'nhom_theo': nhom_theo, 'nhom_theo_choices': NHOM_THEO, 'nhom_theo_label': dict(NHOM_THEO).get(nhom_theo, '')}
    ctx.update(_ctx_mon(request, mon))
    ctx.update(_bo_loc(request))
    ctx['qs'] = _qs_bo(request, 'nhom_theo')
    ctx['qs_xuat'] = _qs_bo(request, 'mon')
    ctx['giu_lai'] = {'mon': mon, 'nhom_theo': nhom_theo}
    return render(request, 'admin/reports/bao_cao_cdr.html', ctx)


@backoffice_required
def xet_tot_nghiep(request):
    """Rà soát nhanh (chưa lập danh sách) theo MỘT chuẩn."""
    mon = _mon(request)
    rows = _rows(request, mon)
    if not (request.GET.get('lop') or request.GET.get('khoa_hoc') or request.GET.get('moc')):
        rows = [r for r in rows if r['nam_cuoi']]
    trang_thai = request.GET.get('trang_thai', '')
    du = sum(bool(r['dat_mon']) for r in rows)
    tong_all = len(rows)
    if trang_thai == 'du':
        rows = [r for r in rows if r['dat_mon']]
    elif trang_thai == 'chua':
        rows = [r for r in rows if not r['dat_mon']]
    page, qs = _page(request, rows)
    ctx = {'page': page, 'qs': qs, 'tong': tong_all, 'du': du, 'chua': tong_all - du, 'trang_thai': trang_thai,
           'giu_lai': {k: v for k, v in (('trang_thai', trang_thai), ('mon', mon)) if v}, 'moc_choices': MOC_CHOICES}
    ctx.update(_ctx_mon(request, mon))
    ctx['qs_mon'] = _qs_bo(request, 'mon', 'trang_thai')
    ctx.update(_bo_loc(request))
    return render(request, 'admin/reports/xet_tot_nghiep.html', ctx)


# ====================================================================== DANH SÁCH CĐR GỬI PHÒNG ĐÀO TẠO
# Phòng ĐT quyết định giao ĐA/KL, công nhận tốt nghiệp; Trung tâm lập + chốt danh sách tình trạng CĐR để cung cấp.
def _loi(resp, mac_dinh):
    try:
        data = resp.json()
    except (AttributeError, ValueError):
        return mac_dinh
    if isinstance(data, dict):
        if data.get('error'):
            return data['error']
        if data:
            return '; '.join(f"{k}: {' '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in data.items())
    return mac_dinh


def _dot_form(request, tao_moi=False):
    data = {
        'ten': (request.POST.get('ten') or '').strip(),
        'loai_moc': request.POST.get('loai_moc') or 'DA_KL',
        'ngay_xet': request.POST.get('ngay_xet') or None,
        'khoa_hoc': (request.POST.get('khoa_hoc') or '').strip(),
        'khoa': request.POST.get('khoa') or None,
        'nganh': request.POST.get('nganh') or None,
        'chuong_trinh': request.POST.get('chuong_trinh') or '',
        'lop': (request.POST.get('lop') or '').strip(),
        'can_cu': (request.POST.get('can_cu') or '').strip(),
        'ghi_chu': (request.POST.get('ghi_chu') or '').strip(),
    }
    if tao_moi:                                  # chuẩn xét chọn khi lập, không đổi sau đó
        data['mon'] = (request.POST.get('mon') or '').upper()
    return data


def _dot_ctx(request):
    ctx = _bo_loc(request)
    ctx['moc_choices'] = MOC_CHOICES
    ctx['mon_dot_choices'] = [('NN', 'CĐR Ngoại ngữ'), ('TH', 'CĐR Tin học')]
    return ctx


@backoffice_required
def dot_xet_list(request):
    if request.method == 'POST':
        if vai_tro(request.user) not in XET_CDR:
            messages.error(request, 'Chỉ cán bộ Trung tâm được lập danh sách.')
            return redirect('dot_xet_list')
        resp = call_api(request, 'POST', STUDENT_SERVICE + 'cdr/dot-xet/', data=_dot_form(request, tao_moi=True))
        if resp is not None and resp.status_code == 201:
            messages.success(request, 'Đã lập danh sách. Kiểm tra rồi bấm "Chốt & gửi Phòng ĐT" – Phòng Đào tạo chỉ thấy danh sách sau khi chốt.')
            return redirect('dot_xet_detail', resp.json()['id'])
        messages.error(request, _loi(resp, 'Không lập được danh sách.'))
        return redirect('dot_xet_list')
    data = _json(request, STUDENT_SERVICE + 'cdr/dot-xet/', {k: request.GET.get(k) for k in ('loai_moc', 'trang_thai', 'mon') if request.GET.get(k)}, {}) or {}
    ctx = _dot_ctx(request)
    ctx.update({'dots': data.get('results', []) if isinstance(data, dict) else [],
                'loc_moc': request.GET.get('loai_moc', ''), 'loc_trang_thai': request.GET.get('trang_thai', ''),
                'loc_mon': request.GET.get('mon', '')})
    return render(request, 'admin/reports/dot_xet_list.html', ctx)


@backoffice_required
def dot_xet_detail(request, pk):
    if request.method == 'POST':
        if vai_tro(request.user) not in XET_CDR:
            messages.error(request, 'Chỉ cán bộ Trung tâm được sửa danh sách.')
            return redirect('dot_xet_detail', pk)
        resp = call_api(request, 'PATCH', STUDENT_SERVICE + f'cdr/dot-xet/{pk}/', data=_dot_form(request))
        ok = resp is not None and resp.status_code == 200
        (messages.success if ok else messages.error)(request, 'Đã lưu thông tin danh sách.' if ok else _loi(resp, 'Không lưu được.'))
        return redirect('dot_xet_detail', pk)
    resp = call_api(request, 'GET', STUDENT_SERVICE + f'cdr/dot-xet/{pk}/')
    dot = resp.json() if resp is not None and resp.status_code == 200 else None
    if not isinstance(dot, dict) or 'id' not in dot:
        messages.error(request, _loi(resp, 'Không tìm thấy danh sách.'))
        return redirect('dot_xet_list')
    trang_thai = request.GET.get('trang_thai', '')
    params = {k: request.GET.get(k) for k in ('trang_thai', 'search') if request.GET.get(k)}
    kq = _json(request, STUDENT_SERVICE + f'cdr/dot-xet/{pk}/ket-qua/', params, {}) or {}
    mon_dot = (dot.get('mon') or '').lower()
    rows = _trang_tri(kq.get('results', []) if isinstance(kq, dict) else [], mon_dot or 'nn')
    page, qs = _page(request, rows)
    q = request.GET.copy()
    for k in ('page', 'trang_thai'):
        q.pop(k, None)
    ctx = _dot_ctx(request)
    ctx.update({
        'dot': dot, 'lich_su': dot.get('lich_su', []), 'page': page, 'qs': qs, 'qs_loc': q.urlencode(),
        'nguon': kq.get('nguon'), 'tong': kq.get('tong', 0), 'du': kq.get('du', 0), 'chua': kq.get('chua', 0),
        'canh_bao_nguon': kq.get('canh_bao_nguon') or [],
        'trang_thai': trang_thai, 'search': request.GET.get('search', ''),
        'da_chot': dot.get('trang_thai') == 'DA_CHOT', 'mon_dot': mon_dot,
        'da_tung_chot': any(x.get('hanh_dong') == 'CHOT' for x in dot.get('lich_su', [])),
    })
    return render(request, 'admin/reports/dot_xet_detail.html', ctx)


@backoffice_required
@require_POST
def dot_xet_chot(request, pk):
    if vai_tro(request.user) not in XET_CDR:
        messages.error(request, 'Chỉ cán bộ Trung tâm được chốt danh sách.')
        return redirect('dot_xet_detail', pk)
    resp = call_api(request, 'POST', STUDENT_SERVICE + f'cdr/dot-xet/{pk}/chot/')
    if resp is not None and resp.status_code == 200:
        d = resp.json()
        messages.success(request, f"Đã chốt danh sách {d.get('ten_mon', 'CĐR')} gửi Phòng Đào tạo: {d.get('so_dat', 0)}/{d.get('so_sv', 0)} sinh viên đạt. "
                                  'Phòng ĐT xem được trên hệ thống; danh sách chỉ xem, không tính lại.')
    else:
        messages.error(request, _loi(resp, 'Không chốt được danh sách.'))
    return redirect('dot_xet_detail', pk)


@backoffice_required
@require_POST
def dot_xet_mo_khoa(request, pk):
    if vai_tro(request.user) not in MO_KHOA_XET:
        messages.error(request, 'Chỉ Quản trị hệ thống được mở khóa danh sách đã gửi.')
        return redirect('dot_xet_detail', pk)
    data = {'ly_do': (request.POST.get('ly_do') or '').strip(), 'nguoi_duyet': (request.POST.get('nguoi_duyet') or '').strip()}
    resp = call_api(request, 'POST', STUDENT_SERVICE + f'cdr/dot-xet/{pk}/mo-khoa/', data=data)
    ok = resp is not None and resp.status_code == 200
    (messages.success if ok else messages.error)(
        request, 'Đã mở khóa (đã ghi lý do, người duyệt). Phòng ĐT tạm không thấy danh sách này cho tới khi chốt lại.' if ok
        else _loi(resp, 'Không mở khóa được.'))
    return redirect('dot_xet_detail', pk)


@backoffice_required
@require_POST
def dot_xet_xoa(request, pk):
    if vai_tro(request.user) not in XET_CDR:
        messages.error(request, 'Không có quyền xoá danh sách.')
        return redirect('dot_xet_detail', pk)
    resp = call_api(request, 'DELETE', STUDENT_SERVICE + f'cdr/dot-xet/{pk}/')
    if resp is not None and resp.status_code == 204:
        messages.success(request, 'Đã xoá danh sách.')
        return redirect('dot_xet_list')
    messages.error(request, _loi(resp, 'Không xoá được danh sách.'))
    return redirect('dot_xet_detail', pk)


@backoffice_required
def dot_xet_export(request, pk):
    resp = call_api(request, 'GET', REPORT_SERVICE + f'xet-cdr/dot/{pk}/')
    if resp is not None and resp.status_code == 200:
        out = HttpResponse(resp.content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        out['Content-Disposition'] = f'attachment; filename="dot_xet_cdr_{pk}.xlsx"'
        return out
    messages.error(request, 'Không xuất được danh sách (Report Service không phản hồi).')
    return redirect('dot_xet_detail', pk)


EXPORTS = {
    'chua-dat': ('export-chua-dat-chuan/', 'danh_sach_chua_dat_cdr.xlsx'),
    'thong-ke': ('export-thong-ke/', 'thong_ke_chuan_dau_ra.xlsx'),
    'xet-tot-nghiep': ('xet-tot-nghiep/', 'xet_dieu_kien_cdr.xlsx'),
}


@backoffice_required
def export_bao_cao(request, loai):
    if loai not in EXPORTS:
        return redirect('bao_cao_cdr')
    path, filename = EXPORTS[loai]
    params = {k: v for k, v in request.GET.items() if v}
    if loai == 'xet-tot-nghiep':
        params['export'] = '1'
    resp = call_api(request, 'GET', REPORT_SERVICE + path, params=params)
    if resp is not None and resp.status_code == 200:
        out = HttpResponse(resp.content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        out['Content-Disposition'] = f'attachment; filename="{filename}"'
        return out
    messages.error(request, 'Không xuất được báo cáo (Report Service không phản hồi).')
    return redirect('bao_cao_cdr')


# ====================================================================== Ý KIẾN TƯ VẤN
@backoffice_required
@require_POST
def ghi_chu_tu_van(request, student_id):
    if vai_tro(request.user) not in TU_VAN:
        messages.error(request, 'Bạn không có quyền ghi ý kiến tư vấn.')
        return redirect('student_detail', student_id=student_id)
    noi_dung = request.POST.get('noi_dung', '').strip()
    if not noi_dung:
        messages.error(request, 'Nội dung trống.')
        return redirect('student_detail', student_id=student_id)
    resp = call_api(request, 'POST', STUDENT_SERVICE + 'ghi-chu-tu-van/', data={
        'sinh_vien': student_id, 'noi_dung': noi_dung,
        'sinh_vien_xem_duoc': request.POST.get('sinh_vien_xem_duoc') == 'on',
        'nguoi_tao': request.user.get_full_name() or request.user.username,
    })
    ok = resp is not None and resp.status_code in (200, 201)
    (messages.success if ok else messages.error)(request, 'Đã lưu ý kiến tư vấn.' if ok else 'Lưu thất bại.')
    return redirect(reverse('student_detail', args=[student_id]) + '#tu-van')


# ====================================================================== NHẬT KÝ
@superadmin_required
def nhat_ky(request):
    from users.models import NhatKyHeThong
    qs = NhatKyHeThong.objects.all()
    p = request.GET
    if p.get('user'):
        qs = qs.filter(username__icontains=p['user'])
    if p.get('hanh_dong'):
        qs = qs.filter(hanh_dong=p['hanh_dong'])
    if p.get('tu_ngay'):
        qs = qs.filter(thoi_gian__date__gte=p['tu_ngay'])
    if p.get('den_ngay'):
        qs = qs.filter(thoi_gian__date__lte=p['den_ngay'])
    if p.get('q'):
        qs = qs.filter(duong_dan__icontains=p['q'])
    page, q = _page(request, qs, 100)
    hanh_dongs = NhatKyHeThong.objects.values_list('hanh_dong', flat=True).distinct().order_by('hanh_dong')
    return render(request, 'admin/system/nhat_ky.html', {
        'page': page, 'qs': q, 'loc': {k: p.get(k, '') for k in ('user', 'hanh_dong', 'tu_ngay', 'den_ngay', 'q')},
        'hanh_dongs': list(hanh_dongs),
    })
