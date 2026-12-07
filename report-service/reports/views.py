# reports/views.py
"""
Báo cáo – thống kê chuẩn đầu ra.

Mọi số liệu CĐR lấy từ bộ máy rà soát duy nhất ở Student Service (/api/sinhvien/bulk-cdr-status/,
/api/cdr/thong-ke/) để màn hình, báo cáo, cảnh báo luôn khớp nhau (QĐ 2323: bậc theo đối tượng,
hiệu lực 60 tháng, chứng chỉ, miễn…). Token của người gọi được chuyển tiếp nên phạm vi
(cán bộ khoa, CVHT) được giữ nguyên.
"""
from datetime import datetime

import pandas as pd
import requests
from django.conf import settings
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .authentication import HumgAccessPolicy, service_headers

STUDENT_API = getattr(settings, 'STUDENT_SERVICE_URL', 'http://127.0.0.1:8001/api/')
EXAM_API = getattr(settings, 'EXAM_SERVICE_URL', 'http://127.0.0.1:8003/api/')

LOC_SV = ('khoa_id', 'nganh_id', 'khoa_hoc', 'lop', 'chuong_trinh', 'search', 'ids',
          'dat_chuan', 'nhom', 'nguy_co', 'muc_do', 'trang_thai_nn', 'trang_thai_th', 'nam_cuoi', 'moc', 'ngay_xet')
CHUONG_TRINH = {'DAI_TRA': 'Đại trà', 'CLC': 'Chất lượng cao', 'TIEN_TIEN': 'Tiên tiến'}


def _headers(request):
    """Chuyển tiếp token của người gọi (giữ vai trò + phạm vi); không có thì dùng token dịch vụ."""
    auth = request.headers.get('Authorization', '')
    return {'Authorization': auth} if auth.startswith('Bearer ') else service_headers()


def _get(url, request, params=None, timeout=60):
    try:
        resp = requests.get(url, params=params, headers=_headers(request), timeout=timeout)
        if resp.status_code == 200:
            return resp.json()
    except requests.RequestException:
        pass
    return None


def _list(data):
    if isinstance(data, dict):
        data = data.get('results', [])
    return data if isinstance(data, list) else []


def cdr_rows(request, **extra):
    params = {k: request.GET.get(k) for k in LOC_SV if request.GET.get(k) not in (None, '')}
    if request.GET.get('khoa') and 'khoa_id' not in params:
        params['khoa_id'] = request.GET['khoa']
    params.update({k: v for k, v in extra.items() if v not in (None, '')})
    return _list(_get(STUDENT_API + 'sinhvien/bulk-cdr-status/', request, params))


def cdr_thong_ke_api(request, nhom_theo='khoa', **extra):
    params = {k: request.GET.get(k) for k in LOC_SV if request.GET.get(k) not in (None, '')}
    params.update(extra)
    params['nhom_theo'] = nhom_theo
    return _get(STUDENT_API + 'cdr/thong-ke/', request, params) or {'tong': {}, 'nhom': []}


def _vn_date(iso):
    if not iso:
        return ''
    try:
        return datetime.strptime(iso[:10], '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        return iso


def _excel_response(sheets, filename):
    """sheets: list[(ten_sheet, DataFrame)]"""
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="{filename}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"'
    with pd.ExcelWriter(response, engine='openpyxl') as writer:
        for name, df in sheets:
            df.to_excel(writer, index=False, sheet_name=name[:31])
            ws = writer.sheets[name[:31]]
            ws.freeze_panes = 'A2'
            for col in ws.columns:
                width = max(len(str(c.value or '')) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(width + 2, 50)
    return response


def _row_excel(i, r):
    return {
        'STT': i,
        'MSSV': r.get('ma_sv', ''),
        'Họ và tên': r.get('ho_ten', ''),
        'Lớp': r.get('lop') or '',
        'Khóa': r.get('khoa_hoc', ''),
        'Khoa': r.get('ten_khoa') or '',
        'Ngành': r.get('ten_nganh') or '',
        'Email trường': r.get('email_truong') or '',
        'Điện thoại': r.get('so_dien_thoai') or '',
        'Chương trình': CHUONG_TRINH.get(r.get('chuong_trinh'), r.get('chuong_trinh') or ''),
        'Tiêu chí áp dụng': r.get('tieu_chi') or '',
        'Quy định áp dụng': r.get('quy_dinh_ap_dung') or '',
        'Mốc xét': r.get('moc_ten') or '',
        'Ngày xét': _vn_date(r.get('ngay_xet')),
        'Bậc NN yêu cầu': r.get('bac_yeu_cau_ngoai_ngu'),
        'Mốc phải đạt': r.get('moc_cdr') or '',
        'Ngoại ngữ': r.get('trang_thai_nn_label', ''),
        'Hình thức đạt NN': r.get('hinh_thuc_nn') or '',
        'Nguồn NN': r.get('nguon_nn') or '',
        'Số, ngày QĐ công nhận NN': r.get('qd_nn') or '',
        'Hạn NN': _vn_date(r.get('han_nn')),
        'Bảo lưu NN': r.get('bao_luu_nn') or '',
        'CNTT': r.get('trang_thai_th_label', ''),
        'Hình thức đạt CNTT': r.get('hinh_thuc_th') or '',
        'Nguồn CNTT': r.get('nguon_th') or '',
        'Số, ngày QĐ công nhận CNTT': r.get('qd_th') or '',
        'Hạn CNTT': _vn_date(r.get('han_th')),
        'Bảo lưu CNTT': r.get('bao_luu_th') or '',
        'Trạng thái hồ sơ': r.get('ho_so_cho') or '',
        'Đạt CĐR': 'Đạt' if r.get('dat_chuan_dau_ra') else 'Chưa đạt',
        'Năm thứ': r.get('nam_thu'),
        'Mức nguy cơ': {'HIGH': 'Cao', 'MEDIUM': 'Trung bình', 'LOW': 'Thấp'}.get(r.get('muc_do'), ''),
        'Nội dung cần chăm sóc': '; '.join(r.get('ly_do_nguy_co') or []),
    }


# ---------- DASHBOARD ----------
@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def dashboard_stats(request):
    rows = cdr_rows(request)
    tong = len(rows)
    dat_nn = sum(r['dat_nn'] for r in rows)
    dat_th = sum(r['dat_th'] for r in rows)
    dat_cdr = sum(r['dat_chuan_dau_ra'] for r in rows)
    theo_khoa, theo_khoa_hoc = {}, {}
    for r in rows:
        k = r.get('ten_khoa') or 'Không xác định'
        theo_khoa[k] = theo_khoa.get(k, 0) + 1
        kh = r.get('khoa_hoc') or 'Không xác định'
        theo_khoa_hoc[kh] = theo_khoa_hoc.get(kh, 0) + 1
    canh_bao = [r for r in rows if r['nguy_co']]
    canh_bao.sort(key=lambda r: ({'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}.get(r['muc_do'], 3), r.get('khoa_hoc') or ''))
    return Response({
        'tong_sinh_vien': tong,
        'dat_ngoai_ngu': dat_nn,
        'dat_tin_hoc': dat_th,
        'dat_chuan_dau_ra': dat_cdr,
        'ti_le_dat_cdr': round(dat_cdr / tong * 100, 2) if tong else 0,
        'nhom': {n: sum(r['nhom'] == n for r in rows) for n in ('DAT', 'CHUA_DAT', 'CHUA_THI')},
        'muc_do': {m: sum(r['muc_do'] == m for r in rows) for m in ('HIGH', 'MEDIUM', 'LOW')},
        'theo_khoa': [{'ten_khoa': k, 'so_luong': v} for k, v in sorted(theo_khoa.items())],
        'theo_khoa_hoc': [{'khoa_hoc': k, 'so_luong': v} for k, v in sorted(theo_khoa_hoc.items())],
        'canh_bao': [{
            'id': r['id'], 'ma_sv': r['ma_sv'], 'ho_ten': r['ho_ten'], 'khoa_hoc': r.get('khoa_hoc'),
            'lop': r.get('lop'), 'dat_nn': r['dat_nn'], 'dat_th': r['dat_th'], 'muc_do': r['muc_do'],
            'ly_do': r['ly_do_nguy_co'],
        } for r in canh_bao[:20]],
        'so_luong_canh_bao': len(canh_bao),
        'updated_at': datetime.now().isoformat(),
    })


# ---------- DANH SÁCH CHƯA ĐẠT ----------
def _chua_dat(request):
    loai = request.GET.get('loai', 'all')       # all | nn | th
    rows = cdr_rows(request)
    if loai == 'nn':
        rows = [r for r in rows if not r['dat_nn']]
    elif loai == 'th':
        rows = [r for r in rows if not r['dat_th']]
    else:
        rows = [r for r in rows if not r['dat_chuan_dau_ra']]
    return rows


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def chua_dat_chuan(request):
    result = []
    for r in _chua_dat(request):
        ly_do = []
        if not r['dat_nn']:
            ly_do.append(f"Ngoại ngữ: {r['trang_thai_nn_label']}")
        if not r['dat_th']:
            ly_do.append(f"CNTT: {r['trang_thai_th_label']}")
        result.append({
            'id': r['id'], 'ma_sv': r['ma_sv'], 'ho_ten': r['ho_ten'],
            'email': r.get('email_truong') or r.get('email_ca_nhan'),
            'email_truong': r.get('email_truong'), 'so_dien_thoai': r.get('so_dien_thoai'),
            'khoa': r.get('ten_khoa') or '', 'khoa_id': r.get('khoa_id'), 'lop': r.get('lop'),
            'nganh': r.get('ten_nganh') or '', 'khoa_hoc': r.get('khoa_hoc'),
            'dat_ngoai_ngu': r['dat_nn'], 'dat_tin_hoc': r['dat_th'], 'dat_chuan_dau_ra': r['dat_chuan_dau_ra'],
            'trang_thai_nn': r['trang_thai_nn'], 'trang_thai_th': r['trang_thai_th'],
            'nhom': r['nhom'], 'muc_do': r['muc_do'], 'nam_thu': r['nam_thu'],
            'ly_do': '; '.join(ly_do), 'ly_do_nguy_co': r['ly_do_nguy_co'],
        })
    return Response({'count': len(result), 'results': result})


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def export_chua_dat_chuan(request):
    rows = _chua_dat(request)
    df = pd.DataFrame([_row_excel(i, r) for i, r in enumerate(rows, 1)])
    if df.empty:
        df = pd.DataFrame(columns=list(_row_excel(1, {}).keys()))
    return _excel_response([('Chua dat CDR', df)], 'danh_sach_chua_dat_chuan')


# ---------- THỐNG KÊ THEO KHOA / NGÀNH / LỚP / KHÓA ----------
def _format_nhom(g, ten_key):
    return {
        ten_key: g['nhom'], 'tong_sv': g['tong'], 'dat_ngoai_ngu': g['dat_nn'], 'dat_tin_hoc': g['dat_th'],
        'dat_chuan_dau_ra': g['dat_cdr'], 'chua_dat': g['chua_dat'], 'chua_thi': g['chua_thi'],
        'nguy_co': g['nguy_co'], 'nam_cuoi_chua_dat': g['nam_cuoi_chua_dat'],
        'ti_le_nn': g['ti_le_nn'], 'ti_le_th': g['ti_le_th'], 'ti_le_dat_cdr': g['ti_le_cdr'],
    }


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def thong_ke_theo_khoa(request):
    data = cdr_thong_ke_api(request, 'khoa')
    return Response([_format_nhom(g, 'ten_khoa') for g in data.get('nhom', [])])


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def thong_ke_theo_nhom(request):
    """?nhom_theo=khoa|nganh|lop|khoa_hoc|chuong_trinh (+ bộ lọc sinh viên)."""
    nhom_theo = request.GET.get('nhom_theo', 'khoa')
    data = cdr_thong_ke_api(request, nhom_theo)
    return Response({
        'nhom_theo': nhom_theo,
        'tong': data.get('tong', {}),
        'nhom': [_format_nhom(g, 'ten') for g in data.get('nhom', [])],
    })


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def export_thong_ke(request):
    """Excel tổng hợp: Toàn trường + theo khoa + ngành + khóa + lớp."""
    labels = {'khoa': 'Khoa', 'nganh': 'Ngành', 'khoa_hoc': 'Khóa', 'lop': 'Lớp', 'chuong_trinh': 'Chương trình'}
    sheets = []
    for key in ('khoa', 'nganh', 'khoa_hoc', 'lop'):
        data = cdr_thong_ke_api(request, key)
        rows = [{
            labels[key]: g['nhom'], 'Tổng SV': g['tong'], 'Đạt NN': g['dat_nn'], 'Tỉ lệ NN (%)': g['ti_le_nn'],
            'Đạt CNTT': g['dat_th'], 'Tỉ lệ CNTT (%)': g['ti_le_th'], 'Đạt CĐR': g['dat_cdr'],
            'Tỉ lệ CĐR (%)': g['ti_le_cdr'], 'Chưa đạt': g['chua_dat'], 'Chưa thi': g['chua_thi'],
            'Nguy cơ': g['nguy_co'], 'Năm cuối chưa đạt': g['nam_cuoi_chua_dat'],
        } for g in data.get('nhom', [])]
        sheets.append((f'Theo {labels[key].lower()}', pd.DataFrame(rows)))
    return _excel_response(sheets, 'thong_ke_chuan_dau_ra')


# ---------- XÉT ĐIỀU KIỆN TỐT NGHIỆP (CĐR) ----------
# Cột theo trả lời khảo sát E3: chương trình, quy định áp dụng, hình thức đạt, số / ngày QĐ, hiệu lực, bảo lưu, hồ sơ chờ
COT_XET = ['STT', 'MSSV', 'Họ và tên', 'Lớp', 'Khóa', 'Khoa', 'Ngành', 'Chương trình', 'Tiêu chí áp dụng',
           'Quy định áp dụng', 'Mốc xét', 'Ngày xét', 'Bậc NN yêu cầu',
           'Ngoại ngữ', 'Hình thức đạt NN', 'Nguồn NN', 'Số, ngày QĐ công nhận NN', 'Hạn NN', 'Bảo lưu NN',
           'CNTT', 'Hình thức đạt CNTT', 'Nguồn CNTT', 'Số, ngày QĐ công nhận CNTT', 'Hạn CNTT', 'Bảo lưu CNTT',
           'Trạng thái hồ sơ', 'Đạt CĐR', 'Nội dung cần chăm sóc']


def _df_xet(rows):
    return pd.DataFrame([{k: v for k, v in _row_excel(i, r).items() if k in COT_XET} for i, r in enumerate(rows, 1)],
                        columns=COT_XET)


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def xet_cdr_dot(request, dot_id):
    """Xuất Excel danh sách của một đợt xét CĐR (đã chốt: bản chụp; chưa chốt: tính trực tiếp)."""
    data = _get(f'{STUDENT_API}cdr/dot-xet/{dot_id}/ket-qua/', request, timeout=120)
    if not isinstance(data, dict) or 'dot' not in data:
        return Response({'error': 'Không lấy được dữ liệu đợt xét'}, status=404)
    dot, rows = data['dot'], data.get('results') or []
    du = [r for r in rows if r.get('dat_chuan_dau_ra')]
    chua = [r for r in rows if not r.get('dat_chuan_dau_ra')]
    thong_tin = [
        ('Tên đợt', dot.get('ten')), ('Mốc xét', dot.get('ten_loai_moc')), ('Ngày xét', _vn_date(dot.get('ngay_xet'))),
        ('Khóa', dot.get('khoa_hoc') or 'Mọi khóa'), ('Khoa', dot.get('ten_khoa') or 'Toàn trường'),
        ('Ngành', dot.get('ten_nganh') or ''), ('Chương trình', CHUONG_TRINH.get(dot.get('chuong_trinh'), '')),
        ('Lớp', dot.get('lop') or ''), ('Căn cứ', dot.get('can_cu') or ''), ('Trạng thái', dot.get('ten_trang_thai')),
        ('Người chốt', dot.get('nguoi_chot') or ''),
        ('Thời điểm chốt', (dot.get('chot_luc') or '')[:16].replace('T', ' ')),
        ('Dữ liệu', 'Bản chụp lúc chốt (không tính lại)' if data.get('nguon') == 'chot'
         else 'Tính trực tiếp – đợt CHƯA chốt, số liệu còn thay đổi'),
        ('Tổng sinh viên', len(rows)), ('Đủ điều kiện CĐR', len(du)), ('Chưa đủ điều kiện', len(chua)),
    ]
    sheets = [('Thong tin dot', pd.DataFrame(thong_tin, columns=['Mục', 'Nội dung'])),
              ('Du dieu kien CDR', _df_xet(du)), ('Chua du dieu kien', _df_xet(chua))]
    return _excel_response(sheets, f'dot_xet_cdr_{dot_id}')
@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def xet_tot_nghiep(request):
    """
    Danh sách rà soát điều kiện CĐR để giao đồ án / xét tốt nghiệp.
    Lọc: khoa_hoc, lop, khoa_id, nganh_id; ?chi_nam_cuoi=1 (mặc định) chỉ lấy SV năm cuối trở lên.
    ?export=1 trả Excel (2 sheet: đủ điều kiện / chưa đủ).
    """
    rows = cdr_rows(request)
    if request.GET.get('chi_nam_cuoi', '1') in ('1', 'true') and not (request.GET.get('lop') or request.GET.get('khoa_hoc')):
        rows = [r for r in rows if r['nam_cuoi']]
    du = [r for r in rows if r['dat_chuan_dau_ra']]
    chua = [r for r in rows if not r['dat_chuan_dau_ra']]
    if request.GET.get('export'):
        return _excel_response([('Du dieu kien CDR', _df_xet(du)), ('Chua du dieu kien', _df_xet(chua))], 'xet_dieu_kien_cdr')
    return Response({
        'tong': len(rows), 'du_dieu_kien': len(du), 'chua_du_dieu_kien': len(chua),
        'results': rows,
    })


# ---------- LỊCH SỬ THI ----------
@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def lich_su_thi_sinh_vien(request, sinh_vien_id):
    sv = _get(f'{STUDENT_API}sinhvien/{sinh_vien_id}/', request)
    if not sv:
        return Response({'error': 'Không tìm thấy sinh viên'}, status=404)
    exams = _list(_get(EXAM_API + 'lichsuthi/', request, {'sinh_vien_id': sinh_vien_id}))
    dot_map = {d.get('id'): d for d in _list(_get(EXAM_API + 'dotthi/', request))}
    result = []
    for e in exams:
        dot = dot_map.get(e.get('dot_thi'), {})
        result.append({
            'id': e.get('id'), 'mon_thi': e.get('mon_thi'), 'ten_dot_thi': dot.get('ten_dot', ''),
            'thi_thu': dot.get('thi_thu', False), 'ngay_thi': e.get('ngay_thi'), 'ca_thi': e.get('ca_thi'),
            'phong_thi': e.get('phong_thi'), 'diem_tong': e.get('diem_tong'), 'xep_loai': e.get('xep_loai'),
            'ket_qua_dat': e.get('ket_qua_dat'), 'ghi_chu': e.get('ghi_chu'), 'co_bao_luu': e.get('co_bao_luu', False),
        })
    khoa = sv.get('khoa_info') or {}
    return Response({
        'sinh_vien': {'ma_sv': sv.get('ma_sv'), 'ho_ten': sv.get('ho_ten'),
                      'khoa': khoa.get('ten_khoa', '') if isinstance(khoa, dict) else '',
                      'khoa_hoc': sv.get('khoa_hoc', '')},
        'lich_su_thi': result,
    })


# ---------- TIẾN ĐỘ / NHÓM ----------
@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def thong_ke_tien_do_cdr(request):
    loai = request.GET.get('loai', 'all')
    rows = cdr_rows(request)
    if loai == 'ngoai_ngu':
        rows = [r for r in rows if not r['dat_nn']]
    elif loai == 'tin_hoc':
        rows = [r for r in rows if not r['dat_th']]
    chi_tiet = [{
        'ma_sv': r['ma_sv'], 'ho_ten': r['ho_ten'], 'khoa': r.get('ten_khoa') or '', 'nganh': r.get('ten_nganh') or '',
        'lop': r.get('lop'), 'khoa_hoc': r.get('khoa_hoc'), 'dat_ngoai_ngu': r['dat_nn'], 'dat_tin_hoc': r['dat_th'],
        'dat_chuan': r['dat_chuan_dau_ra'],
    } for r in rows]
    dat = sum(r['dat_chuan'] for r in chi_tiet)
    return Response({'tong': len(chi_tiet), 'da_dat': dat,
                     'ti_le': round(dat / len(chi_tiet) * 100, 2) if chi_tiet else 0, 'chi_tiet': chi_tiet})


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def thong_ke_sv_theo_nhom(request):
    data = cdr_thong_ke_api(request, 'khoa')
    result = [{'ten_khoa': g['nhom'], 'tong': g['tong'], 'dat': g['dat_cdr'], 'chua_dat': g['tong'] - g['dat_cdr'],
               'ti_le_dat': g['ti_le_cdr']} for g in data.get('nhom', [])]
    return Response({'theo_khoa': sorted(result, key=lambda x: -x['ti_le_dat'])})


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def thong_ke_diem_theo_thoi_gian(request):
    """Phổ điểm / tỉ lệ đạt theo đợt thi (bỏ đợt thi thử). ?mon_thi=CDR_NGOAI_NGU|CDR_TIN_HOC&nam_hoc="""
    mon_thi = request.GET.get('mon_thi', 'CDR_NGOAI_NGU')
    nam_hoc = request.GET.get('nam_hoc')
    exams = _list(_get(EXAM_API + 'lichsuthi/', request, {'mon_thi': mon_thi}))
    dots = {d.get('id'): d for d in _list(_get(EXAM_API + 'dotthi/', request))}
    data = {}
    for e in exams:
        dot = dots.get(e.get('dot_thi')) or {}
        if dot.get('thi_thu') or e.get('diem_tong') is None:
            continue
        if nam_hoc and dot.get('nam_hoc') != nam_hoc:
            continue
        key = dot.get('id')
        d = data.setdefault(key, {'period': dot.get('ten_dot', 'Khác'), 'ngay': dot.get('ngay_bat_dau') or '',
                                  'tong': 0, 'dat': 0, 'diem': []})
        d['tong'] += 1
        d['dat'] += bool(e.get('ket_qua_dat'))
        d['diem'].append(e['diem_tong'])
    result = [{
        'period': d['period'], 'ngay': d['ngay'], 'tong_so_luot_thi': d['tong'], 'so_luot_dat': d['dat'],
        'ti_le_dat': round(d['dat'] / d['tong'] * 100, 2) if d['tong'] else 0,
        'diem_trung_binh': round(sum(d['diem']) / len(d['diem']), 2) if d['diem'] else 0,
    } for d in data.values()]
    return Response({'mon_thi': mon_thi, 'data': sorted(result, key=lambda x: x['ngay'])})


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def thong_ke_bao_luu(request):
    tong = (cdr_thong_ke_api(request, 'khoa').get('tong') or {}).get('tong', 0)
    bao_luu = _list(_get(EXAM_API + 'baoluudiem/', request))
    co_bao_luu = len({b.get('sinh_vien_id') for b in bao_luu})
    return Response({'tong_sinh_vien': tong, 'co_bao_luu': co_bao_luu,
                     'ti_le_bao_luu': round(co_bao_luu / tong * 100, 2) if tong else 0,
                     'tong_ban_ghi_bao_luu': len(bao_luu)})
