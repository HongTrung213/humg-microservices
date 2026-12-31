# -*- coding: utf-8 -*-
"""Nghiệp vụ đăng ký nhận chứng nhận Tin học, Ngoại ngữ (thay form Google Forms "Đăng ký chứng nhận").

Chu kỳ theo tháng: đăng ký từ ngày 1 đến hết tháng -> Trung tâm trả chứng nhận tuần đầu tháng sau.
Trạng thái:
  Chờ xử lý -> Đang làm chứng nhận -> Đã có – mời nhận -> Đã nhận (chính chủ hoặc người được ủy quyền)
  Không đủ điều kiện (bắt buộc lý do) / Đã hủy (sinh viên hủy khi còn Chờ xử lý, hoặc cán bộ hủy).
Điều kiện đạt CĐR do Gateway kiểm tra bằng student-service trước khi gọi; service lưu lại căn cứ lúc đăng ký.
"""
from datetime import date
from io import BytesIO

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import cau_hoi as ch_
from .models import CauHinhChungNhan, DangKyChungNhan as DK

TT = DK.TrangThai
LOAI = dict(DK.Loai.choices)
TEN_TT = dict(TT.choices)

# Trạng thái đích -> các trạng thái được phép chuyển từ đó (cán bộ). Có chiều quay lại để sửa thao tác nhầm.
DUOC_CHUYEN = {
    TT.CHO_XU_LY: {TT.DANG_LAM, TT.TU_CHOI, TT.HUY},
    TT.DANG_LAM: {TT.CHO_XU_LY, TT.DA_CO},
    TT.DA_CO: {TT.CHO_XU_LY, TT.DANG_LAM, TT.DA_NHAN},
    TT.DA_NHAN: {TT.DA_CO},
    TT.TU_CHOI: {TT.CHO_XU_LY, TT.DANG_LAM},
    TT.HUY: {TT.CHO_XU_LY, TT.DANG_LAM, TT.DA_CO},
}


class ChungNhanError(Exception):
    pass


# ------------------------------------------------------------------ tiện ích
def ky_hien_tai(now=None):
    return timezone.localtime(now or timezone.now()).strftime('%Y-%m')


def ky_label(ky):
    """'2026-12' -> '12/2026'."""
    try:
        y, m = ky.split('-')
        return f'{int(m):02d}/{int(y)}'
    except (AttributeError, ValueError):
        return ky or ''


def du_kien_nhan(ky):
    """Tháng đăng ký '2026-12' -> 'tuần đầu tháng 01/2027'."""
    try:
        y, m = (int(x) for x in ky.split('-'))
    except (AttributeError, ValueError):
        return ''
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f'tuần đầu tháng {m:02d}/{y}'


def _chuoi(v, n):
    return ' '.join(str(v or '').split())[:n]


def _ngay(v):
    if not v:
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _gio(dt):
    return timezone.localtime(dt).strftime('%d/%m/%Y %H:%M') if dt else ''


def cau_hinh():
    return CauHinhChungNhan.lay()


def cau_hinh_dict(ch=None):
    ch = ch or cau_hinh()
    k = ky_hien_tai()
    return {'mo_dang_ky': ch.mo_dang_ky, 'huong_dan': ch.huong_dan, 'link_uy_quyen': ch.link_uy_quyen,
            'nguoi_cap_nhat': ch.nguoi_cap_nhat, 'cap_nhat_luc': _gio(ch.cap_nhat_luc),
            'ky_hien_tai': k, 'ky_hien_tai_label': ky_label(k), 'du_kien_nhan': du_kien_nhan(k),
            'cau_hoi': ch.cau_hoi or []}


def cap_nhat_cau_hinh(data, nguoi):
    ch = cau_hinh()
    if 'mo_dang_ky' in data:
        ch.mo_dang_ky = str(data.get('mo_dang_ky')).lower() in ('1', 'true', 'on', 'yes')
    if 'huong_dan' in data:
        ch.huong_dan = str(data.get('huong_dan') or '').strip()[:4000]
    if 'link_uy_quyen' in data:
        link = str(data.get('link_uy_quyen') or '').strip()
        if link and not link.lower().startswith(('https://', 'http://')):
            raise ChungNhanError('Đường dẫn mẫu giấy ủy quyền phải bắt đầu bằng https://')
        ch.link_uy_quyen = link[:500]
    if 'cau_hoi' in data:
        import json
        raw = data.get('cau_hoi')
        try:
            ch.cau_hoi = ch_.chuan_hoa(json.loads(raw or '[]') if isinstance(raw, str) else raw)
        except (ValueError, ch_.CauHoiError) as exc:
            raise ChungNhanError(str(exc) if isinstance(exc, ch_.CauHoiError) else 'Danh sách câu hỏi không hợp lệ.')
    ch.nguoi_cap_nhat = nguoi or ch.nguoi_cap_nhat
    ch.save()
    return ch


def dang_ky_dict(dk):
    return {
        'id': dk.id, 'ma_dang_ky': dk.ma_dang_ky, 'loai': dk.loai, 'loai_label': dk.get_loai_display(),
        'sinh_vien_id': dk.sinh_vien_id, 'ma_sv': dk.ma_sv, 'ho_ten': dk.ho_ten,
        'ngay_sinh': dk.ngay_sinh.isoformat() if dk.ngay_sinh else None,
        'ngay_sinh_text': dk.ngay_sinh.strftime('%d/%m/%Y') if dk.ngay_sinh else '',
        'lop': dk.lop, 'khoa': dk.khoa, 'sdt': dk.sdt, 'email': dk.email,
        'ky': dk.ky, 'ky_label': ky_label(dk.ky), 'du_kien_nhan': du_kien_nhan(dk.ky),
        'can_cu': dk.can_cu, 'ghi_chu': dk.ghi_chu, 'trang_thai': dk.trang_thai,
        'trang_thai_label': dk.get_trang_thai_display(), 'ly_do': dk.ly_do, 'nguoi_nhan_ho': dk.nguoi_nhan_ho,
        'nguoi_tao': dk.nguoi_tao, 'nguoi_xu_ly': dk.nguoi_xu_ly,
        'ngay_dang_ky': dk.ngay_dang_ky.isoformat() if dk.ngay_dang_ky else None,
        'ngay_dang_ky_text': _gio(dk.ngay_dang_ky), 'ngay_cap_nhat_text': _gio(dk.ngay_cap_nhat),
        'ngay_nhan_text': _gio(dk.ngay_nhan),
        'huy_duoc': dk.trang_thai == TT.CHO_XU_LY,
        'tra_loi': [{'nhan': t.get('nhan', ''), 'gia_tri': ch_.chu(t)} for t in dk.tra_loi or []],
    }


# ------------------------------------------------------------------ tạo đăng ký
def _loai_tu(data):
    raw = data.get('loai')
    if isinstance(raw, str):
        raw = [x for x in raw.replace(';', ',').split(',') if x.strip()]
    ds = []
    for x in raw or []:
        x = str(x).strip().upper()
        if x == 'CA_HAI':
            ds += ['TIN_HOC', 'NGOAI_NGU']
        elif x in LOAI:
            ds.append(x)
    ds = list(dict.fromkeys(ds))
    if not ds:
        raise ChungNhanError('Chọn loại chứng nhận: Tin học, Ngoại ngữ hoặc cả hai.')
    return ds


def _tao(ma_sv, data, nguoi_tao=''):
    ma_sv = ''.join(str(ma_sv or '').split())
    if not ma_sv.isdigit() or len(ma_sv) > 20:
        raise ChungNhanError('MSSV không hợp lệ.')
    ho_ten = _chuoi(data.get('ho_ten'), 150)
    if not ho_ten:
        raise ChungNhanError('Thiếu họ tên sinh viên.')
    cac_loai = _loai_tu(data)
    dang_co = {dk.loai: dk for dk in DK.objects.filter(ma_sv=ma_sv, loai__in=cac_loai, trang_thai__in=DK.CON_HIEU_LUC)}
    if dang_co:
        x = next(iter(dang_co.values()))
        raise ChungNhanError(
            f'{ho_ten} ({ma_sv}) đã đăng ký chứng nhận {x.get_loai_display()} – mã {x.ma_dang_ky}, trạng thái '
            f'"{x.get_trang_thai_display()}". Cần cấp lại thì liên hệ Trung tâm.')
    sdt = ''.join(c for c in str(data.get('sdt') or '') if c.isdigit() or c == '+')[:20]
    try:
        tra_loi = ch_.kiem_tra(cau_hinh().cau_hoi, data.get('tra_loi'), bat_buoc=not nguoi_tao)
    except ch_.CauHoiError as exc:
        raise ChungNhanError(str(exc))
    sv_id = data.get('sinh_vien_id')
    chung = dict(tra_loi=tra_loi,
        ma_sv=ma_sv, ho_ten=ho_ten, ngay_sinh=_ngay(data.get('ngay_sinh')), lop=_chuoi(data.get('lop'), 50),
        khoa=_chuoi(data.get('khoa'), 20), sdt=sdt, email=_chuoi(data.get('email'), 150),
        sinh_vien_id=int(sv_id) if str(sv_id or '').isdigit() else None, ky=ky_hien_tai(),
        ghi_chu=_chuoi(data.get('ghi_chu'), 255), nguoi_tao=_chuoi(nguoi_tao, 150))
    try:
        with transaction.atomic():
            return [DK.objects.create(loai=l, can_cu=_chuoi(data.get(f'can_cu_{l}'), 300), **chung) for l in cac_loai]
    except IntegrityError:
        raise ChungNhanError('Đăng ký này vừa được ghi nhận, vui lòng tải lại trang.')


def sinh_vien_dang_ky(ma_sv, data):
    if not cau_hinh().mo_dang_ky:
        raise ChungNhanError('Trung tâm đang tạm dừng nhận đăng ký chứng nhận trên Cổng.')
    if not str(data.get('sdt') or '').strip():
        raise ChungNhanError('Nhập số điện thoại để Trung tâm liên hệ khi có chứng nhận.')
    return _tao(ma_sv, data)


def can_bo_them(data, nguoi):
    """Sinh viên đăng ký trực tiếp tại Trung tâm. Nhập được cả khi đã đóng đăng ký trên Cổng."""
    return _tao(data.get('ma_sv'), data, nguoi_tao=nguoi or 'cán bộ')


def sinh_vien_huy(ma_sv, dk_id):
    dk = DK.objects.filter(pk=dk_id, ma_sv=ma_sv).first()
    if not dk:
        raise ChungNhanError('Không tìm thấy đăng ký.')
    if dk.trang_thai != TT.CHO_XU_LY:
        raise ChungNhanError(f'{dk.ma_dang_ky} đang ở trạng thái "{dk.get_trang_thai_display()}", không hủy được. '
                             'Liên hệ Trung tâm nếu cần thay đổi.')
    dk.trang_thai, dk.ly_do = TT.HUY, 'Sinh viên tự hủy'
    dk.save(update_fields=['trang_thai', 'ly_do', 'ngay_cap_nhat'])
    return dk


# ------------------------------------------------------------------ danh sách, lọc, đổi trạng thái
def loc(params):
    """Lọc theo kỳ (tháng đăng ký), loại, trạng thái, từ khóa. Trả (queryset đã lọc, queryset trước lọc trạng thái)."""
    qs = DK.objects.all()
    ky = str(params.get('ky') or '')
    if len(ky) == 7 and ky[4] == '-':
        qs = qs.filter(ky=ky)
    if params.get('loai') in LOAI:
        qs = qs.filter(loai=params['loai'])
    q = ' '.join(str(params.get('q') or '').split())[:100]
    if q:
        f = Q(ma_sv__icontains=q) | Q(ho_ten__icontains=q) | Q(lop__icontains=q) | Q(sdt__icontains=q)
        code = q.upper()
        if code.startswith('CN') and code[2:].isdigit():
            f |= Q(pk=int(code[2:]))
        qs = qs.filter(f)
    truoc = qs
    tt = params.get('trang_thai') or ''
    if tt in TEN_TT:
        qs = qs.filter(trang_thai=tt)
    return qs, truoc


def danh_sach(params):
    qs, truoc = loc(params)
    dem = {r['trang_thai']: r['n'] for r in truoc.values('trang_thai').annotate(n=Count('id'))}
    dem['ALL'] = sum(dem.values())
    cac_ky = [{'ky': r['ky'], 'label': ky_label(r['ky']), 'n': r['n'],
               'cho': r['cho']} for r in DK.objects.values('ky').annotate(
        n=Count('id'), cho=Count('id', filter=Q(trang_thai=TT.CHO_XU_LY))).order_by('-ky')[:36]]
    rows = [dang_ky_dict(x) for x in qs.order_by('ky', 'trang_thai', 'lop', 'ma_sv', 'loai')[:3000]]
    return {'cau_hinh': cau_hinh_dict(), 'dem': dem, 'cac_ky': cac_ky, 'rows': rows, 'tong': qs.count()}


def dem_cho_xu_ly():
    d = {r['trang_thai']: r['n'] for r in DK.objects.filter(
        trang_thai__in=(TT.CHO_XU_LY, TT.DANG_LAM, TT.DA_CO)).values('trang_thai').annotate(n=Count('id'))}
    return {'cho_xu_ly': d.get(TT.CHO_XU_LY, 0), 'dang_lam': d.get(TT.DANG_LAM, 0), 'da_co': d.get(TT.DA_CO, 0)}


def doi_trang_thai(qs, trang_thai, nguoi, ly_do='', nguoi_nhan_ho=''):
    """Đổi trạng thái hàng loạt. Bỏ qua bản ghi không được chuyển; trả (số đã đổi, danh sách bỏ qua)."""
    if trang_thai not in DUOC_CHUYEN:
        raise ChungNhanError('Trạng thái không hợp lệ.')
    ly_do, nguoi_nhan_ho = _chuoi(ly_do, 255), _chuoi(nguoi_nhan_ho, 150)
    if trang_thai in (TT.TU_CHOI, TT.HUY) and not ly_do:
        raise ChungNhanError('Nhập lý do.')
    ok, bo_qua, now = 0, [], timezone.now()
    for dk in qs.order_by('id')[:5000]:
        if dk.trang_thai == trang_thai:
            continue
        if dk.trang_thai not in DUOC_CHUYEN[trang_thai]:
            bo_qua.append(f'{dk.ma_dang_ky} ({dk.get_trang_thai_display()})')
            continue
        if trang_thai in DK.CON_HIEU_LUC and dk.trang_thai not in DK.CON_HIEU_LUC and DK.objects.filter(
                ma_sv=dk.ma_sv, loai=dk.loai, trang_thai__in=DK.CON_HIEU_LUC).exclude(pk=dk.pk).exists():
            bo_qua.append(f'{dk.ma_dang_ky} (đã có đăng ký khác cùng loại)')
            continue
        cu = dk.trang_thai
        dk.trang_thai, dk.nguoi_xu_ly = trang_thai, nguoi or dk.nguoi_xu_ly
        if trang_thai == TT.DA_NHAN:
            dk.ngay_nhan, dk.nguoi_nhan_ho = now, nguoi_nhan_ho
        elif dk.ngay_nhan:
            dk.ngay_nhan, dk.nguoi_nhan_ho = None, ''
        if ly_do or trang_thai in (TT.TU_CHOI, TT.HUY):
            dk.ly_do = ly_do
        elif cu in (TT.TU_CHOI, TT.HUY):
            dk.ly_do = ''                                   # mở lại: bỏ lý do từ chối / hủy cũ
        dk.save(update_fields=['trang_thai', 'nguoi_xu_ly', 'ngay_nhan', 'nguoi_nhan_ho', 'ly_do', 'ngay_cap_nhat'])
        ok += 1
    return ok, bo_qua


# ------------------------------------------------------------------ xuất Excel
COT = ['STT', 'Mã ĐK', 'MSSV', 'Họ và tên', 'Ngày sinh', 'Lớp', 'Khóa', 'SĐT', 'Email', 'Chứng nhận',
       'Căn cứ đạt CĐR', 'Tháng ĐK', 'Ngày đăng ký', 'Trạng thái', 'Ghi chú của SV', 'Ghi chú của cán bộ',
       'Người nhận hộ', 'Ký nhận']
RONG = (6, 10, 13, 26, 12, 14, 7, 13, 28, 12, 40, 9, 17, 18, 26, 24, 22, 14)


def xuat_excel(qs, tieu_de):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Danh sách'
    ws.append(COT)
    bold, fill = Font(bold=True), PatternFill('solid', fgColor='D9E2F3')
    for c in ws[1]:
        c.font, c.fill, c.alignment = bold, fill, Alignment(horizontal='center', vertical='center', wrap_text=True)
    ds = list(qs.order_by('loai', 'lop', 'ma_sv')[:10000])
    them_cot, lay = ch_.cot_xuat(cau_hinh().cau_hoi, [dk.tra_loi for dk in ds])
    for j, ten in enumerate(them_cot, len(COT) + 1):
        c = ws.cell(row=1, column=j, value=ten)
        c.font, c.fill = bold, PatternFill('solid', fgColor='FCE4D6')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = 30
    for i, dk in enumerate(ds, 1):
        ws.append([i, dk.ma_dang_ky, dk.ma_sv, dk.ho_ten, dk.ngay_sinh.strftime('%d/%m/%Y') if dk.ngay_sinh else '',
                   dk.lop, dk.khoa, dk.sdt, dk.email, dk.get_loai_display(), dk.can_cu, ky_label(dk.ky),
                   _gio(dk.ngay_dang_ky), dk.get_trang_thai_display(), dk.ghi_chu, dk.ly_do, dk.nguoi_nhan_ho, '']
                  + lay(dk.tra_loi))
    for col, w in zip(range(1, len(COT) + 1), RONG):
        ws.column_dimensions[get_column_letter(col)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in (row[2], row[7]):
            c.number_format = '@'
    ws.freeze_panes = 'D2'
    hd = wb.create_sheet('Thông tin')
    for line in (f'{tieu_de} – xuất lúc {timezone.localtime():%H:%M %d/%m/%Y}',
                 'Mỗi dòng là một chứng nhận (sinh viên đăng ký cả Tin học và Ngoại ngữ có hai dòng).',
                 'Cột "Căn cứ đạt CĐR" là kết quả phần mềm ghi nhận lúc sinh viên đăng ký.',
                 'Cột "Ký nhận" để sinh viên hoặc người được ủy quyền ký khi nhận chứng nhận.'):
        hd.append([line])
    hd.column_dimensions['A'].width = 110
    b = BytesIO()
    wb.save(b)
    return b.getvalue()
