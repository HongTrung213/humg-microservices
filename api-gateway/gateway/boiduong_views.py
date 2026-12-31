# -*- coding: utf-8 -*-
"""Đăng ký lớp bồi dưỡng chuẩn đầu ra (CĐR Tin học, CĐR Ngoại ngữ) và lớp TATCPlus – giao diện trên Gateway, dữ liệu ở
training-service (/api/dangky/bd/). Học phí nộp vào tài khoản của Trung tâm bằng mã VietQR.

Luồng:
  1. Cán bộ cấu hình từng loại lớp: mở / đóng đăng ký, học phí, hướng dẫn nộp tiền, sĩ số tối thiểu / tối đa, hình thức.
  2. Sinh viên đăng ký trên Cổng (chọn hình thức học) -> "Đã đăng ký".
  3. Đủ sĩ số tối thiểu theo hình thức -> cảnh báo trên trang tổng quan khi cán bộ đăng nhập.
  4. Sinh viên quét mã QR (tài khoản Trung tâm, đúng học phí, nội dung theo cú pháp). Cán bộ tải file sao kê -> xem
     trước -> xác nhận -> "Đã đối soát". Vẫn dùng được: tải danh sách, đánh dấu, tải lại; hoặc đánh dấu tay trên bảng.
  5. Cán bộ tạo đợt phân lớp từ danh sách đã đối soát + bảo lưu -> sinh viên chọn nhóm, cán bộ xếp người còn lại.
  6. Kết thúc phân lớp: có nhóm -> "Đã xếp lớp"; chưa có nhóm -> "Bảo lưu học phí" (không phải nộp lại).
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import cau_hoi_mau as cq
from .access import admin_required
from .dangky_views import _bao, _chi_sinh_vien, _goi_sv, _json, _ma_sv, _tai_xuong, _tep
from .views import STUDENT_SERVICE, TRAINING_SERVICE, _cached_get_json, call_api, parallel_api_get

BD = TRAINING_SERVICE + 'dangky/bd/'
LOAI = {'CDR_TH': 'CĐR Tin học', 'CDR_NN': 'CĐR Ngoại ngữ', 'TATCPLUS': 'TATCPlus'}
# Lớp nào sinh viên không cần học khi đã đạt: bồi dưỡng CĐR theo môn; TATCPlus khi đã đạt CĐR Ngoại ngữ
DAT_THEO = {'CDR_TH': 'check_dat_tin_hoc', 'CDR_NN': 'check_dat_ngoai_ngu', 'TATCPLUS': 'check_dat_ngoai_ngu'}
PHIEN_SK = 'bd_sao_ke'
LOC = [('CHO_XEP', 'Chờ xếp lớp'), ('DA_DANG_KY', 'Đã đăng ký'), ('DA_DOI_SOAT', 'Đã đối soát'),
       ('BAO_LUU', 'Bảo lưu học phí'), ('DANG_PHAN_LOP', 'Đang phân lớp'), ('DA_XEP_LOP', 'Đã xếp lớp'), ('HUY', 'Đã hủy')]
TONE = {'DA_DANG_KY': 'warning', 'DA_DOI_SOAT': 'info', 'BAO_LUU': 'primary', 'DA_XEP_LOP': 'success', 'HUY': 'secondary'}
CO_TRANG = (25, 50, 100, 200)
KHOA_PHIEN = 'bd_doi_soat'


def _loai(v):
    return v if v in LOAI else 'CDR_TH'


def _ve(loai, **kw):
    qs = '&'.join(f'{k}={v}' for k, v in kw.items() if v)
    return redirect(reverse('bd_dang_ky') + f'?loai={loai}' + (f'&{qs}' if qs else ''))


def canh_bao_bd(request):
    """Cảnh báo cho trang tổng quan: loại lớp có hình thức đã đủ sĩ số tối thiểu để mở lớp. Lỗi -> danh sách rỗng."""
    resp = call_api(request, 'GET', BD + 'canh-bao/')
    data = _json(resp, []) if resp is not None and resp.status_code == 200 else []
    return [x for x in data if isinstance(x, dict) and x.get('du')]


# ================================================================ CÁN BỘ
@admin_required
def bd_dang_ky(request):
    g = request.GET
    loai = _loai(g.get('loai'))
    tt = g.get('trang_thai') if g.get('trang_thai') in dict(LOC) else 'CHO_XEP'
    bl = g.get('bao_luu') if g.get('bao_luu') in ('0', '1') else ''
    params = {'loai': loai, 'trang_thai': tt, 'hinh_thuc': g.get('hinh_thuc', ''), 'q': g.get('q', ''), 'bao_luu': bl}
    r2 = call_api(request, 'GET', BD + 'cau-hinh/')          # cấu hình các loại lớp khác: để chép câu hỏi
    ds_cfg = _json(r2, []) if r2 is not None and r2.status_code == 200 else []
    cfg_khac = {c.get('loai'): c for c in ds_cfg if isinstance(c, dict)} if isinstance(ds_cfg, list) else {}
    resp = call_api(request, 'GET', BD + 'dang-ky/', params=params)
    if resp is None or resp.status_code != 200:
        _bao(request, resp)
        data = {'cau_hinh': {}, 'dem': {}, 'rows': [], 'canh_bao': {}}
    else:
        data = _json(resp, {}) or {}
    dem = data.get('dem') or {}
    for r in data.get('rows') or []:
        r['tone'] = TONE.get(r.get('trang_thai'), 'secondary')
        r['chon_duoc'] = not r.get('dot_id') and r.get('trang_thai') != 'HUY'
    size = next((n for n in CO_TRANG if str(n) == g.get('size')), 50)
    trang = Paginator(data.get('rows') or [], size).get_page(g.get('page'))
    trang.links = list(trang.paginator.get_elided_page_range(trang.number, on_each_side=1, on_ends=1))
    giu = {k: v for k, v in (('loai', loai), ('trang_thai', tt), ('hinh_thuc', g.get('hinh_thuc', '')),
                             ('bao_luu', bl), ('q', g.get('q', '')), ('size', g.get('size', ''))) if v}
    ch = data.get('cau_hinh') or {}
    cb = data.get('canh_bao') or {}
    for h in cb.get('hinh_thuc') or []:
        h['chua'] = h.get('tong', 0) - h.get('da_doi_soat', 0)
    cb['du_ds'] = [h for h in cb.get('hinh_thuc') or [] if h.get('du')]
    cau_hoi = cq.ngu_canh('tatcplus' if loai == 'TATCPLUS' else 'boi_duong', (ch or {}).get('cau_hoi'),
                          so_dang_ky=sum(dem.get(k, 0) for k in ('DA_DANG_KY', 'DA_DOI_SOAT', 'BAO_LUU', 'DA_XEP_LOP', 'HUY')),
                          chep_tu=[{'ten': f'Lớp {t}', 'cau_hoi': c.get('cau_hoi')} for k, t in LOAI.items()
                                   for c in [cfg_khac.get(k) or {}] if k != loai])
    return render(request, 'admin/boiduong/dang_ky.html', {**cau_hoi,
        'loai': loai, 'loai_label': LOAI[loai], 'cac_loai': LOAI.items(), 'ch': ch, 'cb': cb,
        'tk': data.get('tai_khoan') or {}, 'dem': dem,
        'loc': [(k, t, dem.get(k, 0)) for k, t in LOC], 'loc_tt': tt,
        'loc_ht': g.get('hinh_thuc', ''), 'loc_bl': bl, 'loc_q': g.get('q', ''), 'trang': trang, 'size': size, 'co_trang': CO_TRANG,
        'giu_qs': '&'.join(f'{k}={v}' for k, v in giu.items()), 'tong': len(data.get('rows') or []),
        'cho_phan_lop': sum(h.get('da_doi_soat', 0) for h in cb.get('hinh_thuc') or []),
    })


@admin_required
@require_POST
def bd_cau_hinh(request, loai):
    loai = _loai(loai)
    data = {k: request.POST.get(k, '') for k in ('hoc_phi', 'huong_dan_nop_tien', 'si_so_toi_thieu', 'si_so_toi_da',
                                                 'ten_mon', 'mau_noi_dung', 'cac_dot_bao_luu')}
    for k in ('mo_dang_ky', 'cho_truc_tiep', 'cho_truc_tuyen'):
        data[k] = '1' if request.POST.get(k) else '0'
    _bao(request, call_api(request, 'PATCH', BD + f'cau-hinh/{loai}/', data=data))
    return _ve(loai)


@admin_required
@require_POST
def bd_cau_hoi(request, loai):
    loai = _loai(loai)
    ds = cq.json_tu_form(request.POST)
    if ds is None:
        messages.error(request, 'Danh sách câu hỏi không hợp lệ, vui lòng thử lại.')
    else:
        _bao(request, call_api(request, 'PATCH', BD + f'cau-hinh/{loai}/', data={'cau_hoi': ds}))
    return _ve(loai)


@admin_required
@require_POST
def bd_them(request):
    """Cán bộ nhập hộ đăng ký cho sinh viên đến đăng ký tại Trung tâm. Họ tên, lớp, khóa lấy theo hồ sơ sinh viên."""
    loai = _loai(request.POST.get('loai'))
    ma = ''.join(request.POST.get('ma_sv', '').split())
    if not ma.isdigit():
        messages.error(request, 'MSSV gồm các chữ số.')
        return _ve(loai)
    r = call_api(request, 'GET', STUDENT_SERVICE + 'sinhvien/', params={'ma_sv': ma})
    ds = _json(r, []) if r is not None and r.status_code == 200 else []
    ds = ds.get('results', []) if isinstance(ds, dict) else ds
    sv = next((x for x in ds if isinstance(x, dict) and str(x.get('ma_sv')) == ma), None)
    if not sv:
        messages.error(request, f'Không có hồ sơ sinh viên MSSV {ma}. Thêm sinh viên ở mục Sinh viên trước.')
        return _ve(loai)
    c = call_api(request, 'GET', STUDENT_SERVICE + f'sinhvien/{sv["id"]}/cdr-status/')
    cdr = (_json(c, {}) or {}) if c is not None and c.status_code == 200 else {}
    if cdr.get(DAT_THEO[loai]):
        mon = 'CĐR Ngoại ngữ' if loai == 'TATCPLUS' else LOAI[loai]
        messages.warning(request, f'{sv.get("ho_ten", ma)} ({ma}) đã đạt {mon}, không cần học lớp {LOAI[loai]}.')
        return _ve(loai)
    data = {'loai': loai, 'ma_sv': ma, 'hinh_thuc': request.POST.get('hinh_thuc', ''), 'ghi_chu': request.POST.get('ghi_chu', ''),
            'sdt': request.POST.get('sdt', '').strip() or sv.get('so_dien_thoai') or '', 'ho_ten': sv.get('ho_ten', ''),
            'lop': sv.get('lop') or '', 'khoa': sv.get('khoa_hoc') or '',
            'email': sv.get('email_truong') or sv.get('email_ca_nhan') or '',
            'bao_luu_tu': request.POST.get('bao_luu_tu', '')}
    _bao(request, call_api(request, 'POST', BD + 'dang-ky/them/', data=data), ok=(201,))
    return _ve(loai, q=ma, trang_thai='CHO_XEP')


@admin_required
def bd_xuat(request):
    return _tai_xuong(call_api(request, 'GET', BD + 'dang-ky/xuat/', params={'loai': _loai(request.GET.get('loai'))}))


@admin_required
@require_POST
def bd_doi_soat(request):
    """Tải file đã đối soát lên -> trang xem trước. Danh sách id lưu trong phiên để bước xác nhận dùng lại."""
    loai = _loai(request.POST.get('loai'))
    tep = _tep(request, 'tep')
    if not tep:
        messages.error(request, 'Chọn file Excel đã đánh dấu cột "Đã đối soát".')
        return _ve(loai)
    resp = call_api(request, 'POST', BD + 'dang-ky/doi-soat/xem-truoc/', data={'loai': loai}, files=tep)
    if resp is None or resp.status_code != 200:
        _bao(request, resp)
        return _ve(loai)
    kq = _json(resp, {}) or {}
    request.session[KHOA_PHIEN] = {'loai': loai, 'ids': [int(i) for i in kq.get('ids') or []][:5000]}
    return render(request, 'admin/boiduong/doi_soat.html', {'loai': loai, 'loai_label': LOAI[loai], 'kq': kq,
                                                            'ten_tep': request.FILES['tep'].name})


@admin_required
@require_POST
def bd_doi_soat_xac_nhan(request):
    phien = request.session.pop(KHOA_PHIEN, None) or {}
    loai = _loai(phien.get('loai') or request.POST.get('loai'))
    if not phien.get('ids'):
        messages.warning(request, 'Không có đăng ký nào để xác nhận (phiên xem trước đã hết hoặc đã xác nhận).')
        return _ve(loai)
    _bao(request, call_api(request, 'POST', BD + 'dang-ky/trang-thai/',
                           data={'ids': phien['ids'], 'trang_thai': 'DA_DOI_SOAT'}))
    return _ve(loai, trang_thai='DA_DOI_SOAT')


@admin_required
@require_POST
def bd_tai_khoan(request):
    """Tài khoản nhận học phí của Trung tâm (khác tài khoản nhận lệ phí thi của Nhà trường)."""
    p = request.POST
    _bao(request, call_api(request, 'PATCH', BD + 'tai-khoan/', data={
        'ngan_hang_bin': p.get('ngan_hang_bin', ''), 'so_tai_khoan': p.get('so_tai_khoan', ''),
        'ten_tai_khoan': p.get('ten_tai_khoan', '')}))
    return _ve(_loai(p.get('loai')))


@admin_required
@require_POST
def bd_sao_ke(request):
    """File sao kê tài khoản Trung tâm -> phần mềm tự khớp với đăng ký cả 3 loại lớp -> trang xem trước. Giao dịch liên
    quan lưu trong phiên để bước xác nhận dùng lại."""
    loai = _loai(request.POST.get('loai'))
    tep = _tep(request, 'tep')
    if not tep:
        messages.error(request, 'Chọn file sao kê (.xlsx, .xls, .csv).')
        return _ve(loai)
    resp = call_api(request, 'POST', BD + 'sao-ke/xem-truoc/', data={}, files=tep)
    if resp is None or resp.status_code != 200:
        _bao(request, resp)
        return _ve(loai)
    kq = _json(resp, {}) or {}
    request.session[PHIEN_SK] = {'loai': loai, 'giao_dich': (kq.get('giao_dich') or [])[:3000]}
    return render(request, 'admin/boiduong/sao_ke.html', {'kq': kq, 'loai': loai, 'ten_tep': request.FILES['tep'].name})


@admin_required
@require_POST
def bd_sao_ke_xac_nhan(request):
    phien = request.session.pop(PHIEN_SK, None) or {}
    loai = _loai(phien.get('loai'))
    if not phien.get('giao_dich'):
        messages.warning(request, 'Không có giao dịch để ghi nhận (phiên xem trước đã hết hoặc đã xác nhận).')
        return _ve(loai)
    _bao(request, call_api(request, 'POST', BD + 'sao-ke/xac-nhan/', data={'giao_dich': phien['giao_dich']}))
    return _ve(loai, trang_thai='DA_DOI_SOAT')


@admin_required
@require_POST
def bd_trang_thai(request):
    loai = _loai(request.POST.get('loai'))
    ids = [x for x in request.POST.getlist('ids') if x.isdigit()]
    if not ids:
        messages.warning(request, 'Chọn ít nhất một đăng ký.')
    else:
        _bao(request, call_api(request, 'POST', BD + 'dang-ky/trang-thai/', data={
            'ids': [int(x) for x in ids], 'trang_thai': request.POST.get('trang_thai', ''),
            'ly_do': request.POST.get('ly_do', '')}))
    tro_ve = {k: request.POST.get('_' + k, '') for k in ('trang_thai', 'hinh_thuc', 'bao_luu', 'q', 'size', 'page')}
    return _ve(loai, **tro_ve)


@admin_required
@require_POST
def bd_phan_lop(request):
    loai = _loai(request.POST.get('loai'))
    data = {k: request.POST.get(k, '') for k in ('ten', 'semester', 'academic_year', 'start_at', 'end_at')}
    data['loai'] = loai
    data['hinh_thuc'] = [m for m in request.POST.getlist('hinh_thuc') if m in ('OFFLINE', 'ONLINE')]
    if not data['hinh_thuc']:
        messages.error(request, 'Chọn ít nhất một hình thức học để phân lớp.')
        return _ve(loai)
    resp = call_api(request, 'POST', BD + 'phan-lop/', data=data)
    if _bao(request, resp, ok=(201,)):
        return redirect('dk_dot_detail', did=(_json(resp, {}) or {}).get('id'))
    return _ve(loai)


# ================================================================ SINH VIÊN (Cổng)
def _ho_so(request, ma_sv):
    """Hồ sơ + trạng thái CĐR của sinh viên đang đăng nhập (student-service). Lỗi -> ({}, {})."""
    sv = _cached_get_json(STUDENT_SERVICE + f'sinhvien/?ma_sv={ma_sv}', ttl=120) or []
    if isinstance(sv, dict):
        sv = sv.get('results', [])
    sv = next((x for x in sv if isinstance(x, dict) and str(x.get('ma_sv')) == ma_sv), None) if isinstance(sv, list) else None
    if not sv:
        return {}, {}
    url = STUDENT_SERVICE + f'sinhvien/{sv["id"]}/cdr-status/'
    cdr = _cached_get_json(url, ttl=60) or parallel_api_get(request, [url], ttl=60).get(url) or {}
    return sv, cdr if isinstance(cdr, dict) else {}


@login_required
def sv_bd(request):
    chan = _chi_sinh_vien(request)
    if chan:
        return chan
    ma = _ma_sv(request)
    sv, cdr = _ho_so(request, ma)
    dat = {k: bool(cdr.get(v)) for k, v in DAT_THEO.items()}
    if request.method == 'POST':
        loai = request.POST.get('loai')
        if loai not in LOAI:
            messages.error(request, 'Chọn loại lớp bồi dưỡng.')
        elif not sv:
            messages.error(request, 'Chưa có hồ sơ sinh viên trên hệ thống. Vui lòng liên hệ Trung tâm.')
        elif dat[loai]:
            mon = 'CĐR Ngoại ngữ' if loai == 'TATCPLUS' else LOAI[loai]
            messages.info(request, f'Bạn đã đạt {mon}, không cần đăng ký lớp {LOAI[loai]}.')
        else:
            data = {'loai': loai, 'hinh_thuc': request.POST.get('hinh_thuc', ''), 'sdt': request.POST.get('sdt', ''),
                    'ghi_chu': request.POST.get('ghi_chu', ''), 'ho_ten': sv.get('ho_ten', ''), 'lop': sv.get('lop') or '',
                    'khoa': sv.get('khoa_hoc') or '', 'email': sv.get('email_truong') or sv.get('email_ca_nhan') or '',
                    'bao_luu_tu': request.POST.get('bao_luu_tu', '') if request.POST.get('da_nop_truoc') else '',
                    'tra_loi': cq.tra_loi_tu_form(request.POST)}
            _bao(request, _goi_sv('POST', f'bd/sv/{ma}/dang-ky/', json=data), ok=(201,))
        return redirect('students:bd')
    resp = _goi_sv('GET', f'bd/sv/{ma}/')
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Hệ thống đăng ký lớp đang bận, vui lòng thử lại sau ít phút.')
    data = (_json(resp, {}) or {}) if resp is not None and resp.status_code == 200 else {}
    from .dangkythi_views import _qr        # import muộn: dangkythi_views dùng _ho_so của module này
    dang_ky = data.get('dang_ky') or []
    for r in dang_ky:
        r['tone'] = TONE.get(r.get('trang_thai'), 'secondary')
        r['qr_anh'] = _qr(r['qr']) if r.get('qr') else None
    cac_loai = []
    for ch in data.get('cau_hinh') or []:
        hien_tai = next((r for r in dang_ky if r['loai'] == ch['loai'] and r['trang_thai'] in
                         ('DA_DANG_KY', 'DA_DOI_SOAT', 'BAO_LUU', 'DA_XEP_LOP')), None)
        cac_loai.append({'ch': ch, 'dat': dat.get(ch['loai']), 'hien_tai': hien_tai})
    return render(request, 'students/boiduong.html', {
        'cac_loai': cac_loai, 'lich_su': dang_ky, 'sv': sv, 'sdt': (sv or {}).get('so_dien_thoai', ''),
        'tk': data.get('tai_khoan') or {},
        'chon': request.GET.get('loai') if request.GET.get('loai') in LOAI else ''})


@login_required
@require_POST
def sv_bd_huy(request, dk_id):
    chan = _chi_sinh_vien(request)
    if chan:
        return chan
    _bao(request, _goi_sv('POST', f'bd/sv/{_ma_sv(request)}/huy/{int(dk_id)}/', json={}))
    return redirect('students:bd')
