"""
Danh sách sinh viên đủ điều kiện học tiếng Anh chính khóa (cung cấp cho Phòng Đào tạo).

Đủ điều kiện khi có MỘT trong hai kết quả (đã nhập trong các đợt của trang Đợt thi):
  - Bài kiểm tra Trình độ ngoại ngữ (TĐNN) đạt từ điểm đạt của đợt (mặc định 50/100);
  - Hoàn thành Tiếng Anh tăng cường (TATC): chuyên cần Đạt và điểm kiểm tra từ 50/100.
Kết quả thi / học đã công bố là đã được duyệt -> nhập vào là tính luôn. Đợt thi thử không tính.
Phạm vi dữ liệu (khoa, lớp phụ trách) do các service lọc theo JWT của người xem.
"""
from datetime import date
from io import BytesIO

from django.http import HttpResponse
from django.shortcuts import render

from .access import backoffice_required
from .cdr_views import _page
from .views import EXAM_SERVICE, STUDENT_SERVICE, call_api, parallel_api_get

NGUON = {'TA_DAU_VAO': 'TĐNN', 'TATC': 'TATC'}
TRANG_THAI = [('du', 'Đủ điều kiện'), ('khong', 'Chưa đủ điều kiện')]


def _ngay_vn(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if len(iso) == 10 else iso


def _list(data):
    if isinstance(data, dict):
        data = data.get('results', [])
    return data if isinstance(data, list) else []


def _get(request, url, params=None):
    resp = call_api(request, 'GET', url, params=params)
    if resp is not None and resp.status_code == 200:
        try:
            return resp.json()
        except ValueError:
            pass
    return []


def du_lieu(request):
    """Mỗi sinh viên một dòng: đủ điều kiện nếu có ít nhất một lần TĐNN / TATC đạt."""
    ls = _list(_get(request, EXAM_SERVICE + 'lichsuthi/', {'mon_thi': 'TA_DAU_VAO,TATC'}))
    dots = {d.get('id'): d for d in _list(_get(request, EXAM_SERVICE + 'dotthi/'))}
    sv_url = STUDENT_SERVICE + 'sinhvien/'
    sv_map = {sv.get('id'): sv for sv in _list(parallel_api_get(request, [sv_url], ttl=120).get(sv_url))}

    theo_sv = {}
    for l in ls:
        dot = dots.get(l.get('dot_thi')) or {}
        if dot.get('thi_thu') or l.get('mon_thi') not in NGUON:
            continue
        if l.get('diem_tong') is None and not l.get('xep_loai'):
            continue                                   # chưa có kết quả
        l['_dot'] = dot
        theo_sv.setdefault(l.get('sinh_vien_id'), []).append(l)

    rows = []
    for sid, lans in theo_sv.items():
        sv = sv_map.get(sid)
        if not sv:
            continue                                   # ngoài phạm vi người xem
        lans.sort(key=lambda x: (x['_dot'].get('ngay_ket_thuc') or x['_dot'].get('ngay_bat_dau') or '', x.get('id') or 0))
        dat = [x for x in lans if x.get('ket_qua_dat')]
        can_cu = dat[0] if dat else lans[-1]           # lần đạt đầu tiên, hoặc lần gần nhất nếu chưa đạt
        dot = can_cu['_dot']
        rows.append({
            'sinh_vien_id': sid,
            'ma_sv': sv.get('ma_sv', ''),
            'ho_ten': sv.get('ho_ten', ''),
            'lop': sv.get('lop') or '',
            'khoa_hoc': sv.get('khoa_hoc') or '',
            'ten_khoa': (sv.get('khoa_info') or {}).get('ten_khoa', ''),
            'du': bool(dat),
            'nguon': NGUON[can_cu['mon_thi']],
            'ma_dot': dot.get('ma_dot', ''),
            'ten_dot': dot.get('ten_dot', ''),
            'ngay': (dot.get('ngay_ket_thuc') or dot.get('ngay_bat_dau') or '')[:10],
            'ngay_vn': _ngay_vn((dot.get('ngay_ket_thuc') or dot.get('ngay_bat_dau') or '')[:10]),
            'so_qd': dot.get('so_qd_cong_nhan') or '',
            'diem': can_cu.get('diem_tong'),
            'chuyen_can': can_cu.get('chuyen_can') or '',
            'nhom': can_cu.get('nhom') or '',
            'so_lan': len(lans),
            'ghi_chu': can_cu.get('ghi_chu') or '',
        })
    rows.sort(key=lambda r: (r['khoa_hoc'], r['lop'], (r['ho_ten'].split() or [''])[-1], r['ho_ten']))
    return rows


def _loc(request, rows):
    q = (request.GET.get('q') or '').strip().lower()
    khoa_hoc = request.GET.get('khoa_hoc') or ''
    nguon = request.GET.get('nguon') or ''
    tt = request.GET.get('trang_thai') or ''
    if q:
        rows = [r for r in rows if q in r['ma_sv'].lower() or q in r['ho_ten'].lower() or q in r['lop'].lower()]
    if khoa_hoc:
        rows = [r for r in rows if r['khoa_hoc'] == khoa_hoc]
    if nguon:
        rows = [r for r in rows if r['nguon'] == nguon]
    if tt == 'du':
        rows = [r for r in rows if r['du']]
    elif tt == 'khong':
        rows = [r for r in rows if not r['du']]
    return rows


def _excel(rows):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    navy = PatternFill('solid', fgColor='0A3D91')
    thin = Side(style='thin', color='C9D6E8')
    wb = Workbook()
    wb.remove(wb.active)
    header = ['STT', 'Mã sinh viên', 'Họ và tên', 'Lớp', 'Khóa', 'Khoa', 'Căn cứ', 'Đợt', 'Điểm', 'Chuyên cần (TATC)',
              'Ngày kết thúc đợt', 'Số QĐ công nhận', 'Ghi chú']
    for title, du in (('Du dieu kien', True), ('Chua du dieu kien', False)):
        ds = [r for r in rows if r['du'] == du]
        ws = wb.create_sheet(title)
        ws.append(['TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT – TRUNG TÂM NGOẠI NGỮ - TIN HỌC HUMG'])
        ws.append([('DANH SÁCH SINH VIÊN ĐỦ ĐIỀU KIỆN HỌC TIẾNG ANH CHÍNH KHÓA' if du
                    else 'DANH SÁCH SINH VIÊN CHƯA ĐỦ ĐIỀU KIỆN HỌC TIẾNG ANH CHÍNH KHÓA')])
        ws.append([f'Căn cứ: bài kiểm tra TĐNN đạt hoặc hoàn thành Tiếng Anh tăng cường (TATC). '
                   f'Số sinh viên: {len(ds)}. Ngày xuất: {date.today():%d/%m/%Y}'])
        ws.append(header)
        for c in range(1, len(header) + 1):
            cell = ws.cell(row=4, column=c)
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = navy
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        for i, r in enumerate(ds, 1):
            ngay = r['ngay_vn']
            ws.append([i, r['ma_sv'], r['ho_ten'], r['lop'], r['khoa_hoc'], r['ten_khoa'], r['nguon'], r['ma_dot'],
                       r['diem'], r['chuyen_can'] if r['nguon'] == 'TATC' else '', ngay, r['so_qd'], r['ghi_chu']])
        for row in ws.iter_rows(min_row=4, max_row=ws.max_row):
            for cell in row:
                cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
        ws['A1'].font = Font(bold=True, color='0A3D91')
        ws['A2'].font = Font(bold=True, size=13, color='0A3D91')
        ws['A3'].font = Font(italic=True, color='667085')
        for c, w in enumerate([6, 14, 26, 14, 8, 26, 9, 16, 8, 12, 13, 18, 30], 1):
            ws.column_dimensions[get_column_letter(c)].width = w
        ws.freeze_panes = 'D5'
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resp['Content-Disposition'] = f'attachment; filename="du_dieu_kien_hoc_TA_chinh_khoa_{date.today():%Y%m%d}.xlsx"'
    return resp


@backoffice_required
def ta_chinh_khoa(request):
    tat_ca = du_lieu(request)
    rows = _loc(request, tat_ca)
    if request.GET.get('xuat') == '1':
        return _excel(rows)
    page, qs = _page(request, rows)
    return render(request, 'admin/reports/ta_chinh_khoa.html', {
        'page': page, 'qs': qs,
        'tong': len(tat_ca),
        'du': sum(1 for r in tat_ca if r['du']),
        'khong': sum(1 for r in tat_ca if not r['du']),
        'du_tdnn': sum(1 for r in tat_ca if r['du'] and r['nguon'] == 'TĐNN'),
        'du_tatc': sum(1 for r in tat_ca if r['du'] and r['nguon'] == 'TATC'),
        'khoa_hocs': sorted({r['khoa_hoc'] for r in tat_ca if r['khoa_hoc']}, reverse=True),
        'trang_thai_choices': TRANG_THAI,
        'loc': {k: request.GET.get(k, '') for k in ('q', 'khoa_hoc', 'nguon', 'trang_thai')},
        'so_dong_loc': len(rows),
    })
