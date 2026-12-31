# -*- coding: utf-8 -*-
"""Đăng ký dự thi chuẩn đầu ra (CĐR CNTT, CĐR Ngoại ngữ) – giao diện trên Gateway, dữ liệu ở exam-service
(/api/dangkythi/). Thay form Google Forms đăng ký thi.

Luồng:
  1. Cán bộ nhập tài khoản nhận lệ phí của Nhà trường (một lần) và mở đăng ký cho từng đợt thi: hạn đăng ký, lệ phí,
     hạn hủy được hoàn lệ phí.
  2. Sinh viên CHƯA ĐẠT môn của đợt đăng ký trên Cổng -> nhận mã đăng ký DTxxxxx và mã VietQR (đúng tài khoản, số tiền,
     nội dung "DTxxxxx MSSV").
  3. Cán bộ tải file sao kê -> phần mềm tự khớp mã đăng ký, so số tiền -> xem trước -> xác nhận "Đã nộp lệ phí".
     (Khi Nhà trường ký API báo có, ngân hàng báo trực tiếp vào exam-service.) Vẫn dùng được file đánh x như lớp bồi dưỡng.
  4. Sinh viên hủy sau khi nộp (trong hạn) -> "Chờ hoàn lệ phí" -> xuất danh sách cho Phòng Tài chính – Kế toán ->
     "Đã hoàn lệ phí".
  5. Xuất danh sách dự thi (đã nộp lệ phí) để xếp ca, phòng thi.
"""
import requests
import segno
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
from .dangky_views import _json, _ma_sv, _tep
from .views import EXAM_SERVICE, STUDENT_SERVICE, _cache, _svc_headers, call_api

DKT = EXAM_SERVICE + 'dangkythi/'
LOC = [('DA_DANG_KY', 'Chờ nộp lệ phí'), ('DA_DOI_SOAT', 'Đã nộp lệ phí'), ('CHO_HOAN_TIEN', 'Chờ hoàn lệ phí'),
       ('DA_HOAN_TIEN', 'Đã hoàn lệ phí'), ('HUY', 'Đã hủy'), ('ALL', 'Tất cả')]
LOC_HT = [('', 'Mọi hình thức'), ('TOAN_PHAN', 'Thi đủ các phần'), ('BAO_LUU', 'Bảo lưu một phần'),
          ('CAN_KIEM_TRA', 'Bảo lưu cần kiểm tra')]
TONE = {'DA_DANG_KY': 'warning', 'DA_DOI_SOAT': 'success', 'CHO_HOAN_TIEN': 'info', 'DA_HOAN_TIEN': 'primary',
        'HUY': 'secondary'}
CO_TRANG = (25, 50, 100, 200)
DAT = {'th': 'check_dat_tin_hoc', 'nn': 'check_dat_ngoai_ngu'}
PHIEN_X, PHIEN_SK = 'dkt_doi_soat', 'dkt_sao_ke'


def _bao(request, resp, ok=(200, 201)):
    data = _json(resp, {}) if resp is not None else {}
    if resp is not None and resp.status_code in ok:
        if isinstance(data, dict) and data.get('message'):
            messages.success(request, data['message'])
        try:                                   # thẻ "Việc cần làm" ở Tổng quan thấy ngay số chờ nộp / đã nộp mới
            _cache.incr('api_cache_ver')
        except ValueError:
            _cache.set('api_cache_ver', 1, None)
        return True
    if resp is None:
        messages.error(request, 'Không kết nối được exam-service (cổng 8003). Vui lòng thử lại sau ít phút.')
    elif isinstance(data, dict) and data.get('detail'):
        messages.error(request, data['detail'])
    else:
        messages.error(request, f'Thao tác thất bại (mã {resp.status_code}).')
    return False


def _goi_sv(method, path, **kw):
    try:
        fn = requests.get if method == 'GET' else requests.post
        return fn(DKT + path, headers=_svc_headers(), timeout=15, **kw)
    except requests.RequestException:
        return None


def _tai_xuong(resp, ten='danh-sach.xlsx'):
    if resp is None or resp.status_code != 200:
        raise Http404('Không xuất được danh sách')
    out = HttpResponse(resp.content, content_type=resp.headers.get('Content-Type', 'application/octet-stream'))
    out['Content-Disposition'] = resp.headers.get('Content-Disposition', f'attachment; filename="{ten}"')
    out['X-Content-Type-Options'] = 'nosniff'
    return out


def _qr(payload):
    """Mã VietQR: SVG để hiện trên trang, PNG để sinh viên lưu ảnh rồi quét từ thư viện ảnh trong app ngân hàng."""
    q = segno.make(payload, error='m')
    svg = q.svg_inline(border=2, omitsize=True).replace('<svg ', '<svg style="width:100%;height:auto;display:block" ', 1)
    return {'svg': svg, 'png': q.png_data_uri(scale=8, border=3)}


def _hinh_thuc_gui(p):
    """Câu 5–7 của form đăng ký: thi đủ / bảo lưu một phần (đợt, phần được bảo lưu)."""
    ht = 'BAO_LUU' if p.get('hinh_thuc') == 'BAO_LUU' else 'TOAN_PHAN'
    if ht == 'TOAN_PHAN':
        return {'hinh_thuc': ht}
    return {'hinh_thuc': ht, 'dot_bao_luu': p.get('dot_bao_luu', ''), 'phan_bao_luu': p.get('phan_bao_luu', '')}


def _ho_so_gui(sv):
    return {'ho_ten': sv.get('ho_ten', ''), 'ngay_sinh': sv.get('ngay_sinh') or '', 'lop': sv.get('lop') or '',
            'khoa': sv.get('khoa_hoc') or '', 'email': sv.get('email_truong') or sv.get('email_ca_nhan') or '',
            'sinh_vien_id': sv.get('id')}


# ================================================================ SINH VIÊN (Cổng)
@login_required
def sv_dkt(request):
    if vai_tro(request.user) != 'student':
        messages.info(request, 'Trang đăng ký thi dành cho tài khoản sinh viên. Cán bộ quản lý tại trang quản trị.')
        return redirect('dkt_dang_ky' if vai_tro(request.user) in ('admin', 'staff') else 'students:home')
    ma = _ma_sv(request)
    sv, cdr = _ho_so(request, ma)
    resp = _goi_sv('GET', f'sv/{ma}/', params={'sinh_vien_id': (sv or {}).get('id') or ''})
    data = (_json(resp, {}) or {}) if resp is not None and resp.status_code == 200 else {}
    if request.method == 'POST':
        did = request.POST.get('dot_id', '')
        dot = next((d for d in data.get('dot_mo') or [] if str(d.get('id')) == did), None)
        if not dot:
            messages.error(request, 'Đợt thi không còn nhận đăng ký.')
        elif not sv:
            messages.error(request, 'Chưa có hồ sơ sinh viên trên hệ thống. Vui lòng liên hệ Trung tâm.')
        elif not cdr:
            messages.error(request, 'Chưa kiểm tra được kết quả chuẩn đầu ra của bạn. Vui lòng thử lại sau ít phút.')
        elif cdr.get(DAT[dot['cdr']]):
            messages.info(request, f'Bạn đã đạt (hoặc được miễn) {dot["mon"]}, không cần đăng ký thi.')
        else:
            body = dict(_ho_so_gui(sv), sdt=request.POST.get('sdt', ''), ghi_chu=request.POST.get('ghi_chu', ''),
                        tra_loi=cq.tra_loi_tu_form(request.POST, dot.get('cau_hoi')), **_hinh_thuc_gui(request.POST))
            _bao(request, _goi_sv('POST', f'sv/{ma}/dang-ky/{int(did)}/', json=body), ok=(201,))
        return redirect('students:dkt')
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Hệ thống đăng ký thi đang bận, vui lòng thử lại sau ít phút.')
    dang_ky = data.get('dang_ky') or []
    for r in dang_ky:
        r['tone'] = TONE.get(r.get('trang_thai'), 'secondary')
        if r.get('qr'):
            r['qr_anh'] = _qr(r['qr'])
    cac_dot = []
    for d in data.get('dot_mo') or []:
        hien_tai = next((r for r in dang_ky if r.get('dot_id') == d['id'] and r.get('trang_thai') != 'HUY'), None)
        cac_dot.append({'d': d, 'dat': bool(cdr.get(DAT[d['cdr']])) if cdr else False, 'hien_tai': hien_tai})
    id_mo = {d['id'] for d in data.get('dot_mo') or []}
    khac = [r for r in dang_ky if r.get('dot_id') not in id_mo and r.get('trang_thai') in
            ('DA_DANG_KY', 'DA_DOI_SOAT', 'CHO_HOAN_TIEN')]          # đợt đã đóng đăng ký nhưng còn việc cần theo dõi
    return render(request, 'students/dangkythi.html', {
        'cac_dot': cac_dot, 'khac': khac, 'lich_su': dang_ky, 'tk': data.get('tai_khoan') or {}, 'sv': sv,
        'co_cdr': bool(cdr), 'sdt': (sv or {}).get('so_dien_thoai', '')})


@login_required
@require_POST
def sv_dkt_huy(request, dk_id):
    if vai_tro(request.user) != 'student':
        return redirect('students:home')
    _bao(request, _goi_sv('POST', f'sv/{_ma_sv(request)}/huy/{int(dk_id)}/', json={}))
    return redirect('students:dkt')


# ================================================================ CÁN BỘ
def _ve(dot='', **kw):
    qs = urlencode({k: v for k, v in dict(dot=dot, **kw).items() if v})
    return redirect(reverse('dkt_dang_ky') + (f'?{qs}' if qs else ''))


@admin_required
def dkt_dang_ky(request):
    g = request.GET
    r = call_api(request, 'GET', DKT + 'dot/')
    tong = (_json(r, {}) or {}) if r is not None and r.status_code == 200 else {}
    if not tong:
        _bao(request, r)
    dots = tong.get('dot') or []
    dot_id = g.get('dot', '')
    if not any(str(d['id']) == dot_id for d in dots):
        dot_id = str(next((d['id'] for d in dots if d.get('mo_dang_ky')), dots[0]['id'] if dots else ''))
    tt = g.get('trang_thai') if g.get('trang_thai') in dict(LOC) else 'DA_DANG_KY'
    q = ' '.join(g.get('q', '').split())[:100]
    ht = g.get('hinh_thuc') if g.get('hinh_thuc') in dict(LOC_HT) else ''
    data = {}
    if dot_id:
        resp = call_api(request, 'GET', DKT + f'dot/{dot_id}/',
                        params={'trang_thai': '' if tt == 'ALL' else tt, 'q': q, 'hinh_thuc': ht})
        if resp is not None and resp.status_code == 200:
            data = _json(resp, {}) or {}
        else:
            _bao(request, resp)
    rows = data.get('rows') or []
    for x in rows:
        x['tone'] = TONE.get(x.get('trang_thai'), 'secondary')
    size = next((n for n in CO_TRANG if str(n) == g.get('size')), 50)
    trang = Paginator(rows, size).get_page(g.get('page'))
    trang.links = list(trang.paginator.get_elided_page_range(trang.number, on_each_side=1, on_ends=1))
    dot = data.get('dot') or {}
    dem = dot.get('dem') or {}
    giu = {k: v for k, v in (('dot', dot_id), ('trang_thai', tt), ('q', q), ('hinh_thuc', ht),
                             ('size', g.get('size', ''))) if v}
    # Câu hỏi của đợt: mẫu theo form cũ điền sẵn tên đợt trước cùng môn; chép được từ đợt khác
    truoc = ''
    if dot:
        cung = [d for d in dots if d.get('loai') == dot.get('loai') and not d.get('thi_thu')]
        vi_tri = next((i for i, d in enumerate(cung) if d['id'] == dot['id']), None)
        if vi_tri is not None and vi_tri + 1 < len(cung):       # danh sách mới nhất trước
            truoc = cung[vi_tri + 1]['ten_dot']
    cau_hoi = cq.ngu_canh('thi_cdr', dot.get('cau_hoi'), so_dang_ky=dem.get('ALL', 0), dot_truoc=truoc,
                          chep_tu=[{'ten': d['ten_dot'], 'cau_hoi': d.get('cau_hoi')} for d in dots
                                   if d['id'] != dot.get('id')])
    return render(request, 'admin/dangkythi/dang_ky.html', {**cau_hoi,
        'dots': dots, 'dot': dot, 'dot_id': dot_id, 'tk': tong.get('tai_khoan') or {}, 'cho_hoan': tong.get('cho_hoan', 0),
        'tabs': [(k, t, dem.get(k, 0) if k != 'ALL' else dem.get('ALL', 0)) for k, t in LOC], 'loc_tt': tt, 'loc_q': q,
        'loc_ht': ht, 'loc_ht_ds': LOC_HT, 'bao_luu': data.get('bao_luu') or {},
        'trang': trang, 'size': size, 'co_trang': CO_TRANG, 'tong': data.get('tong', len(rows)), 'giu_qs': urlencode(giu)})


@admin_required
@require_POST
def dkt_cau_hinh(request, dot_id):
    p = request.POST
    data = {'mo_dang_ky': '1' if p.get('mo_dang_ky') else '0', 'han_dang_ky': p.get('han_dang_ky', ''),
            'han_hoan_tien': p.get('han_hoan_tien', ''), 'le_phi': p.get('le_phi', ''),
            'le_phi_bao_luu': p.get('le_phi_bao_luu', ''), 'cac_dot_bao_luu': p.get('cac_dot_bao_luu', ''),
            'huong_dan_nop_tien': p.get('huong_dan_nop_tien', ''),
            'nguong_bao_luu_1': p.get('nguong_bao_luu_1', ''), 'nguong_bao_luu_2': p.get('nguong_bao_luu_2', '')}
    _bao(request, call_api(request, 'PATCH', DKT + f'dot/{int(dot_id)}/cau-hinh/', data=data))
    return _ve(dot_id)


@admin_required
@require_POST
def dkt_cau_hoi(request, dot_id):
    ds = cq.json_tu_form(request.POST)
    if ds is None:
        messages.error(request, 'Danh sách câu hỏi không hợp lệ, vui lòng thử lại.')
    else:
        _bao(request, call_api(request, 'PATCH', DKT + f'dot/{int(dot_id)}/cau-hinh/', data={'cau_hoi': ds}))
    return _ve(dot_id)


@admin_required
@require_POST
def dkt_tai_khoan(request):
    p = request.POST
    _bao(request, call_api(request, 'PATCH', DKT + 'tai-khoan/', data={
        'ngan_hang_bin': p.get('ngan_hang_bin', ''), 'so_tai_khoan': p.get('so_tai_khoan', ''),
        'ten_tai_khoan': p.get('ten_tai_khoan', ''), 'mau_noi_dung': p.get('mau_noi_dung', '')}))
    return _ve(p.get('dot', ''))


@admin_required
@require_POST
def dkt_hinh_thuc(request, dk_id):
    """Sửa hình thức dự thi khi sinh viên chọn nhầm (chưa nộp lệ phí) – số tiền và mã QR đổi theo."""
    p = request.POST
    _bao(request, call_api(request, 'PATCH', DKT + f'dang-ky/{int(dk_id)}/hinh-thuc/', data=_hinh_thuc_gui(p)))
    return _ve(p.get('_dot', ''), trang_thai=p.get('_trang_thai', ''), q=p.get('_q', ''), hinh_thuc=p.get('_hinh_thuc', ''))


@admin_required
@require_POST
def dkt_them(request, dot_id):
    """Nhập hộ cho sinh viên đăng ký tại Trung tâm. Sinh viên đã đạt môn của đợt không được thêm."""
    p = request.POST
    ma = ''.join(p.get('ma_sv', '').split())
    if not ma.isdigit():
        messages.error(request, 'MSSV gồm các chữ số.')
        return _ve(dot_id)
    r = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/', params={'ma_sv': ma})
    ds = _json(r, []) if r is not None and r.status_code == 200 else []
    ds = ds.get('results', []) if isinstance(ds, dict) else ds
    sv = next((x for x in ds if isinstance(x, dict) and str(x.get('ma_sv')) == ma), None)
    if not sv:
        messages.error(request, f'Không có hồ sơ sinh viên MSSV {ma}. Thêm sinh viên ở mục Sinh viên trước.')
        return _ve(dot_id)
    c = call_api(request, 'GET', STUDENT_SERVICE + f'sinhvien/{sv["id"]}/cdr-status/')
    cdr = (_json(c, {}) or {}) if c is not None and c.status_code == 200 else {}
    cdr_mon = 'th' if p.get('loai') == 'CDR_TH' else 'nn'
    if cdr.get(DAT[cdr_mon]):
        messages.warning(request, f'{sv.get("ho_ten", ma)} ({ma}) đã đạt hoặc được miễn môn của đợt này, không cần thi.')
        return _ve(dot_id, q=ma, trang_thai='ALL')
    data = dict(_ho_so_gui(sv), ma_sv=ma, ghi_chu=p.get('ghi_chu', ''),
                sdt=p.get('sdt', '').strip() or sv.get('so_dien_thoai') or '', **_hinh_thuc_gui(p))
    _bao(request, call_api(request, 'POST', DKT + f'dot/{int(dot_id)}/them/', data=data), ok=(201,))
    return _ve(dot_id, q=ma, trang_thai='ALL')


@admin_required
@require_POST
def dkt_trang_thai(request):
    p = request.POST
    dot_id, loc_tt, q = p.get('_dot', ''), p.get('_trang_thai', ''), p.get('_q', '')
    data = {'trang_thai': p.get('trang_thai', ''), 'ly_do': p.get('ly_do', ''), 'so_tien_hoan': p.get('so_tien_hoan', '')}
    if p.get('tat_ca'):
        data.update(tat_ca='1', dot_id=dot_id, trang_thai_loc='' if loc_tt == 'ALL' else loc_tt, q=q)
    else:
        ids = [x for x in p.getlist('ids') if x.isdigit()]
        if not ids:
            messages.warning(request, 'Chọn ít nhất một đăng ký.')
            return _ve(dot_id, trang_thai=loc_tt, q=q, hinh_thuc=p.get('_hinh_thuc', ''))
        data['ids'] = ','.join(ids)
    _bao(request, call_api(request, 'POST', DKT + 'trang-thai/', data=data))
    return _ve(dot_id, trang_thai=loc_tt, q=q, hinh_thuc=p.get('_hinh_thuc', ''), size=p.get('_size', ''),
               page=p.get('_page', ''))


@admin_required
def dkt_xuat(request, dot_id):
    kieu = 'xuat-du-thi' if request.GET.get('kieu') == 'du-thi' else 'xuat-doi-soat'
    return _tai_xuong(call_api(request, 'GET', DKT + f'dot/{int(dot_id)}/{kieu}/'))


@admin_required
def dkt_xuat_hoan(request):
    tt = 'DA_HOAN_TIEN' if request.GET.get('trang_thai') == 'DA_HOAN_TIEN' else 'CHO_HOAN_TIEN'
    return _tai_xuong(call_api(request, 'GET', DKT + 'hoan-tien/xuat/', params={'trang_thai': tt}))


@admin_required
@require_POST
def dkt_doi_soat(request, dot_id):
    """File đánh x (cách thủ công) -> trang xem trước; danh sách id lưu trong phiên cho bước xác nhận."""
    tep = _tep(request, 'tep')
    if not tep:
        messages.error(request, 'Chọn file Excel đã đánh dấu cột "Đã đối soát".')
        return _ve(dot_id)
    resp = call_api(request, 'POST', DKT + f'dot/{int(dot_id)}/doi-soat/xem-truoc/', data={}, files=tep)
    if resp is None or resp.status_code != 200:
        _bao(request, resp)
        return _ve(dot_id)
    kq = _json(resp, {}) or {}
    request.session[PHIEN_X] = {'dot': int(dot_id), 'ids': [int(i) for i in kq.get('ids') or []][:5000]}
    return render(request, 'admin/dangkythi/doi_soat.html', {'kq': kq, 'dot': kq.get('dot') or {},
                                                             'ten_tep': request.FILES['tep'].name})


@admin_required
@require_POST
def dkt_doi_soat_xac_nhan(request):
    phien = request.session.pop(PHIEN_X, None) or {}
    if not phien.get('ids'):
        messages.warning(request, 'Không có đăng ký nào để xác nhận (phiên xem trước đã hết hoặc đã xác nhận).')
        return _ve(phien.get('dot', ''))
    _bao(request, call_api(request, 'POST', DKT + 'trang-thai/', data={'ids': phien['ids'], 'trang_thai': 'DA_DOI_SOAT'}))
    return _ve(phien['dot'], trang_thai='DA_DOI_SOAT')


@admin_required
@require_POST
def dkt_sao_ke(request):
    """File sao kê -> phần mềm tự khớp mã đăng ký -> trang xem trước. Giao dịch liên quan lưu trong phiên để xác nhận."""
    dot_id = request.POST.get('dot', '')
    tep = _tep(request, 'tep')
    if not tep:
        messages.error(request, 'Chọn file sao kê (.xlsx, .xls, .csv).')
        return _ve(dot_id)
    resp = call_api(request, 'POST', DKT + 'sao-ke/xem-truoc/', data={}, files=tep)
    if resp is None or resp.status_code != 200:
        _bao(request, resp)
        return _ve(dot_id)
    kq = _json(resp, {}) or {}
    request.session[PHIEN_SK] = {'dot': dot_id, 'giao_dich': (kq.get('giao_dich') or [])[:3000]}
    return render(request, 'admin/dangkythi/sao_ke.html', {'kq': kq, 'dot_id': dot_id,
                                                           'ten_tep': request.FILES['tep'].name})


@admin_required
@require_POST
def dkt_sao_ke_xac_nhan(request):
    phien = request.session.pop(PHIEN_SK, None) or {}
    if not phien.get('giao_dich'):
        messages.warning(request, 'Không có giao dịch để ghi nhận (phiên xem trước đã hết hoặc đã xác nhận).')
        return _ve(phien.get('dot', ''))
    _bao(request, call_api(request, 'POST', DKT + 'sao-ke/xac-nhan/', data={'giao_dich': phien['giao_dich']}))
    return _ve(phien.get('dot', ''), trang_thai='DA_DOI_SOAT')
