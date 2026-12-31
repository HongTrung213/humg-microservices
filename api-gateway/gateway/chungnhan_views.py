# -*- coding: utf-8 -*-
"""Đăng ký nhận chứng nhận Tin học, Ngoại ngữ – giao diện trên Gateway, dữ liệu ở certificate-service (/api/chungnhan/).
Thay form Google Forms "Đăng ký chứng nhận tin học, ngoại ngữ".

Luồng:
  1. Sinh viên đã đạt CĐR vào Cổng > Đăng ký chứng nhận, chọn Tin học / Ngoại ngữ / cả hai. Họ tên, ngày sinh, lớp lấy
     theo hồ sơ; phần mềm tự kiểm tra kết quả CĐR (không phải khai ngày thi, điểm như form cũ).
  2. Đăng ký từ ngày 1 đến hết tháng -> Trung tâm trả chứng nhận tuần đầu tháng sau.
  3. Cán bộ lọc theo tháng, xuất Excel (có cột Ký nhận), chuyển trạng thái: Đang làm -> Đã có (mời nhận) -> Đã nhận
     (ghi người nhận hộ nếu có giấy ủy quyền). Không đủ điều kiện / Hủy phải có lý do.
"""
import requests
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from . import cau_hoi_mau as cq
from .access import admin_required, vai_tro
from .boiduong_views import _ho_so
from .dangky_views import _json, _ma_sv
from .views import CERT_SERVICE, STUDENT_SERVICE, _svc_headers, call_api

CN = CERT_SERVICE + 'chungnhan/'
LOAI = {'TIN_HOC': 'Tin học', 'NGOAI_NGU': 'Ngoại ngữ'}
KHOA_CDR = {'TIN_HOC': 'th', 'NGOAI_NGU': 'nn'}
LOC = [('CHO_XU_LY', 'Chờ xử lý'), ('DANG_LAM', 'Đang làm'), ('DA_CO', 'Đã có – mời nhận'), ('DA_NHAN', 'Đã nhận'),
       ('TU_CHOI', 'Không đủ điều kiện'), ('HUY', 'Đã hủy'), ('ALL', 'Tất cả')]
TONE = {'CHO_XU_LY': 'warning', 'DANG_LAM': 'info', 'DA_CO': 'primary', 'DA_NHAN': 'success', 'TU_CHOI': 'danger',
        'HUY': 'secondary'}
CO_TRANG = (25, 50, 100, 200)


def _bao(request, resp, ok=(200, 201)):
    """Hiện thông báo của certificate-service; trả True nếu thành công."""
    data = _json(resp, {}) if resp is not None else {}
    if resp is not None and resp.status_code in ok:
        if isinstance(data, dict) and data.get('message'):
            messages.success(request, data['message'])
        return True
    if resp is None:
        messages.error(request, 'Không kết nối được certificate-service (cổng 8004). Vui lòng thử lại sau ít phút.')
    elif isinstance(data, dict) and data.get('detail'):
        messages.error(request, data['detail'])
    else:
        messages.error(request, f'Thao tác thất bại (mã {resp.status_code}).')
    return False


def _goi_sv(method, path, **kw):
    """Gọi certificate-service bằng token dịch vụ thay mặt sinh viên đã đăng nhập."""
    try:
        fn = requests.get if method == 'GET' else requests.post
        return fn(CN + path, headers=_svc_headers(), timeout=15, **kw)
    except requests.RequestException:
        return None


def _mon(cdr):
    """Tình trạng CĐR từng loại chứng nhận: chỉ trạng thái "Đạt" mới được đăng ký (Miễn / Không yêu cầu thì không cần)."""
    out = []
    for loai, ten in LOAI.items():
        k = KHOA_CDR[loai]
        tt = cdr.get(f'trang_thai_{k}') or ''
        out.append({'loai': loai, 'ten': ten, 'trang_thai': tt, 'trang_thai_label': cdr.get(f'trang_thai_{k}_label') or '',
                    'nguon': cdr.get(f'nguon_{k}') or '', 'dat': tt == 'DAT', 'khong_can': tt in ('MIEN', 'KHONG_YEU_CAU')})
    return out


def _ho_so_gui(sv):
    return {'ho_ten': sv.get('ho_ten', ''), 'ngay_sinh': sv.get('ngay_sinh') or '', 'lop': sv.get('lop') or '',
            'khoa': sv.get('khoa_hoc') or '', 'email': sv.get('email_truong') or sv.get('email_ca_nhan') or '',
            'sinh_vien_id': sv.get('id')}


# ================================================================ SINH VIÊN (Cổng)
@login_required
def sv_cn(request):
    if vai_tro(request.user) != 'student':
        messages.info(request, 'Trang đăng ký chứng nhận dành cho tài khoản sinh viên. Cán bộ xử lý tại trang quản trị.')
        return redirect('cn_dang_ky' if vai_tro(request.user) in ('admin', 'staff') else 'students:home')
    ma = _ma_sv(request)
    sv, cdr = _ho_so(request, ma)
    mon = _mon(cdr)
    if request.method == 'POST':
        chon = [x for x in request.POST.getlist('loai') if x in LOAI]
        chua_dat = [m['ten'] for m in mon if m['loai'] in chon and not m['dat']]
        if not chon:
            messages.error(request, 'Chọn loại chứng nhận cần đăng ký.')
        elif not sv:
            messages.error(request, 'Chưa có hồ sơ sinh viên trên hệ thống. Vui lòng liên hệ Trung tâm.')
        elif not cdr:
            messages.error(request, 'Chưa kiểm tra được kết quả chuẩn đầu ra của bạn. Vui lòng thử lại sau ít phút.')
        elif chua_dat:
            messages.error(request, f'Hệ thống chưa ghi nhận bạn đạt CĐR {", ".join(chua_dat)}. Nếu bạn đã thi đạt, '
                                    'hãy gửi Yêu cầu hỗ trợ kèm ngày thi và điểm để Trung tâm kiểm tra.')
        else:
            data = dict(_ho_so_gui(sv), loai=chon, sdt=request.POST.get('sdt', ''), ghi_chu=request.POST.get('ghi_chu', ''),
                        tra_loi=cq.tra_loi_tu_form(request.POST))
            for m in mon:
                if m['loai'] in chon:
                    data[f'can_cu_{m["loai"]}'] = m['nguon']
            _bao(request, _goi_sv('POST', f'sv/{ma}/dang-ky/', json=data), ok=(201,))
        return redirect('students:cn')
    resp = _goi_sv('GET', f'sv/{ma}/')
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Hệ thống đăng ký chứng nhận đang bận, vui lòng thử lại sau ít phút.')
    data = (_json(resp, {}) or {}) if resp is not None and resp.status_code == 200 else {}
    dang_ky = data.get('dang_ky') or []
    for r in dang_ky:
        r['tone'] = TONE.get(r.get('trang_thai'), 'secondary')
    for m in mon:
        m['hien_tai'] = next((r for r in dang_ky if r.get('loai') == m['loai'] and r.get('trang_thai') in
                              ('CHO_XU_LY', 'DANG_LAM', 'DA_CO', 'DA_NHAN')), None)
    ch = data.get('cau_hinh') or {}
    co_the = [m for m in mon if m['dat'] and not m['hien_tai']]
    return render(request, 'students/chungnhan.html', {
        'mon': mon, 'co_the': co_the, 'ch': ch, 'lich_su': dang_ky, 'sv': sv, 'co_cdr': bool(cdr),
        'sdt': (sv or {}).get('so_dien_thoai', ''), 'ket_noi': bool(data)})


@login_required
@require_POST
def sv_cn_huy(request, dk_id):
    if vai_tro(request.user) != 'student':
        return redirect('students:home')
    _bao(request, _goi_sv('POST', f'sv/{_ma_sv(request)}/huy/{int(dk_id)}/', json={}))
    return redirect('students:cn')


# ================================================================ CÁN BỘ
def _loc(g):
    tt = g.get('trang_thai') if g.get('trang_thai') in dict(LOC) else 'CHO_XU_LY'
    return {'ky': g.get('ky', '') if len(g.get('ky', '')) == 7 else '', 'loai': g.get('loai') if g.get('loai') in LOAI else '',
            'trang_thai': tt, 'q': ' '.join(g.get('q', '').split())[:100]}


def _ve(**kw):
    qs = urlencode({k: v for k, v in kw.items() if v})
    return redirect(reverse('cn_dang_ky') + (f'?{qs}' if qs else ''))


@admin_required
def cn_dang_ky(request):
    g = request.GET
    loc = _loc(g)
    params = dict(loc, trang_thai='' if loc['trang_thai'] == 'ALL' else loc['trang_thai'])
    resp = call_api(request, 'GET', CN, params=params)
    if resp is None or resp.status_code != 200:
        _bao(request, resp)
        data = {}
    else:
        data = _json(resp, {}) or {}
    dem = data.get('dem') or {}
    rows = data.get('rows') or []
    for r in rows:
        r['tone'] = TONE.get(r.get('trang_thai'), 'secondary')
    size = next((n for n in CO_TRANG if str(n) == g.get('size')), 50)
    trang = Paginator(rows, size).get_page(g.get('page'))
    trang.links = list(trang.paginator.get_elided_page_range(trang.number, on_each_side=1, on_ends=1))
    giu = {k: v for k, v in (*loc.items(), ('size', g.get('size', ''))) if v}
    ch = data.get('cau_hinh') or {}
    return render(request, 'admin/chungnhan/dang_ky.html', {
        **cq.ngu_canh('chung_nhan', ch.get('cau_hoi'), so_dang_ky=sum(v for k, v in dem.items() if k != 'ALL')),
        'ch': ch, 'cac_ky': data.get('cac_ky') or [], 'loc': loc,
        'tabs': [(k, t, dem.get(k, 0)) for k, t in LOC], 'trang': trang, 'size': size, 'co_trang': CO_TRANG,
        'tong': data.get('tong', len(rows)), 'cac_loai': LOAI.items(),
        'giu_qs': urlencode(giu), 'xuat_qs': urlencode({k: v for k, v in loc.items() if v})})


@admin_required
@require_POST
def cn_cau_hinh(request):
    data = {'mo_dang_ky': '1' if request.POST.get('mo_dang_ky') else '0',
            'huong_dan': request.POST.get('huong_dan', ''), 'link_uy_quyen': request.POST.get('link_uy_quyen', '')}
    _bao(request, call_api(request, 'PATCH', CN + 'cau-hinh/', data=data))
    return _ve()


@admin_required
@require_POST
def cn_cau_hoi(request):
    ds = cq.json_tu_form(request.POST)
    if ds is None:
        messages.error(request, 'Danh sách câu hỏi không hợp lệ, vui lòng thử lại.')
    else:
        _bao(request, call_api(request, 'PATCH', CN + 'cau-hinh/', data={'cau_hoi': ds}))
    return _ve()


@admin_required
@require_POST
def cn_them(request):
    """Cán bộ nhập hộ cho sinh viên đăng ký trực tiếp tại Trung tâm. Hồ sơ, căn cứ đạt lấy từ phần mềm."""
    p = request.POST
    ma = ''.join(p.get('ma_sv', '').split())
    chon = ['TIN_HOC', 'NGOAI_NGU'] if p.get('loai') == 'CA_HAI' else [p.get('loai')] if p.get('loai') in LOAI else []
    if not ma.isdigit() or not chon:
        messages.error(request, 'Nhập MSSV (chữ số) và chọn loại chứng nhận.')
        return _ve()
    r = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/', params={'ma_sv': ma})
    ds = _json(r, []) if r is not None and r.status_code == 200 else []
    ds = ds.get('results', []) if isinstance(ds, dict) else ds
    sv = next((x for x in ds if isinstance(x, dict) and str(x.get('ma_sv')) == ma), None)
    if not sv:
        messages.error(request, f'Không có hồ sơ sinh viên MSSV {ma}. Thêm sinh viên ở mục Sinh viên trước.')
        return _ve()
    c = call_api(request, 'GET', STUDENT_SERVICE + f'sinhvien/{sv["id"]}/cdr-status/')
    mon = {m['loai']: m for m in _mon((_json(c, {}) or {}) if c is not None and c.status_code == 200 else {})}
    bo_qua = bool(p.get('bo_qua_kiem_tra'))
    chua = [mon[l]['ten'] for l in chon if not mon[l]['dat']]
    if chua and not bo_qua:
        messages.warning(request, f'{sv.get("ho_ten", ma)} ({ma}) chưa được ghi nhận đạt CĐR {", ".join(chua)} trên phần '
                                  'mềm. Kiểm tra kết quả, hoặc chọn "Cán bộ đã kiểm tra minh chứng" nếu sinh viên có '
                                  'kết quả chưa nhập.')
        return _ve(q=ma, trang_thai='ALL')
    data = dict(_ho_so_gui(sv), ma_sv=ma, loai=','.join(chon), ghi_chu=p.get('ghi_chu', ''),
                sdt=p.get('sdt', '').strip() or sv.get('so_dien_thoai') or '')
    for l in chon:
        data[f'can_cu_{l}'] = mon[l]['nguon'] if mon[l]['dat'] else 'Cán bộ kiểm tra minh chứng (chưa có trên phần mềm)'
    _bao(request, call_api(request, 'POST', CN + 'them/', data=data), ok=(201,))
    return _ve(q=ma, trang_thai='ALL')


@admin_required
@require_POST
def cn_trang_thai(request):
    p = request.POST
    data = {'trang_thai': p.get('trang_thai', ''), 'ly_do': p.get('ly_do', ''), 'nguoi_nhan_ho': p.get('nguoi_nhan_ho', '')}
    loc = {k: p.get('_' + k, '') for k in ('ky', 'loai', 'trang_thai', 'q')}
    if p.get('tat_ca'):
        data.update(tat_ca='1', ky=loc['ky'], loai=loc['loai'], q=loc['q'],
                    trang_thai_loc='' if loc['trang_thai'] == 'ALL' else loc['trang_thai'])
    else:
        ids = [x for x in p.getlist('ids') if x.isdigit()]
        if not ids:
            messages.warning(request, 'Chọn ít nhất một đăng ký.')
            return _ve(**loc, size=p.get('_size', ''), page=p.get('_page', ''))
        data['ids'] = ','.join(ids)
    _bao(request, call_api(request, 'POST', CN + 'trang-thai/', data=data))
    return _ve(**loc, size=p.get('_size', ''), page=p.get('_page', ''))


@admin_required
def cn_xuat(request):
    loc = _loc(request.GET)
    params = dict(loc, trang_thai='' if loc['trang_thai'] == 'ALL' else loc['trang_thai'])
    resp = call_api(request, 'GET', CN + 'xuat/', params=params)
    if resp is None or resp.status_code != 200:
        raise Http404('Không xuất được danh sách')
    out = HttpResponse(resp.content, content_type=resp.headers.get('Content-Type', 'application/octet-stream'))
    out['Content-Disposition'] = resp.headers.get('Content-Disposition', 'attachment; filename="DangKyChungNhan.xlsx"')
    out['X-Content-Type-Options'] = 'nosniff'
    return out
