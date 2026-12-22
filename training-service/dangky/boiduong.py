"""Nghiệp vụ đăng ký lớp bồi dưỡng chuẩn đầu ra (CĐR Tin học, CĐR Ngoại ngữ).

Luồng đã chốt với Trung tâm (12/2026):
1. Cấu hình theo loại lớp: mở / đóng đăng ký, học phí và hướng dẫn nộp tiền, sĩ số tối thiểu để mở lớp, sĩ số tối đa.
2. Sinh viên đăng ký trên Cổng, chọn hình thức học -> Đã đăng ký.
3. Số sinh viên chờ xếp lớp (chưa có lớp) của một hình thức đạt sĩ số tối thiểu -> cán bộ thấy cảnh báo khi đăng nhập.
4. Cán bộ tải danh sách chưa có lớp (gồm bảo lưu), đối soát học phí NGOÀI phần mềm, tải lại file đã đánh dấu cột
   "Đã đối soát" -> xem trước -> xác nhận -> Đã đối soát. Bổ sung thủ công: tích từng sinh viên.
5. Cán bộ tạo đợt phân lớp (đợt chọn nhóm V15) từ danh sách đã đối soát (gồm bảo lưu); sinh viên tự chọn nhóm,
   cán bộ xếp người chưa chọn. Kết thúc phân lớp: có nhóm -> Đã xếp lớp; chưa có nhóm -> Bảo lưu học phí.
"""
import math
import re
import unicodedata
from io import BytesIO

from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import LOAI_CDR, CampaignStudent, Campaign, CauHinhLopBoiDuong, ClassGroup, DangKyBoiDuong, Registration
from .modes import LearningMode, phone_for

TT = DangKyBoiDuong.TrangThai
TEN_LOAI = dict(LOAI_CDR)
TEN_HINH_THUC = dict(LearningMode.choices)
TEN_MON_MAC_DINH = {'CDR_TH': 'Bồi dưỡng chuẩn đầu ra Tin học', 'CDR_NN': 'Bồi dưỡng chuẩn đầu ra Ngoại ngữ'}


class BoiDuongError(Exception):
    pass


# ------------------------------------------------------------------ cấu hình
def cau_hinh(loai):
    if loai not in TEN_LOAI:
        raise BoiDuongError('Loại lớp không hợp lệ.')
    obj, _ = CauHinhLopBoiDuong.objects.get_or_create(loai=loai, defaults={'ten_mon': TEN_MON_MAC_DINH[loai]})
    return obj


def tat_ca_cau_hinh():
    return [cau_hinh(loai) for loai, _ in LOAI_CDR]


def cau_hinh_dict(ch):
    return {'loai': ch.loai, 'loai_label': ch.get_loai_display(), 'mo_dang_ky': ch.mo_dang_ky, 'hoc_phi': ch.hoc_phi,
            'hoc_phi_text': f'{ch.hoc_phi:,}'.replace(',', '.') + ' đồng' if ch.hoc_phi else '',
            'huong_dan_nop_tien': ch.huong_dan_nop_tien, 'si_so_toi_thieu': ch.si_so_toi_thieu,
            'si_so_toi_da': ch.si_so_toi_da, 'ten_mon': ch.ten_mon or TEN_MON_MAC_DINH[ch.loai],
            'cho_truc_tiep': ch.cho_truc_tiep, 'cho_truc_tuyen': ch.cho_truc_tuyen,
            'hinh_thuc': [{'value': m, 'label': TEN_HINH_THUC[m]} for m in ch.hinh_thuc],
            'updated_by': ch.updated_by, 'updated_at': ch.updated_at.isoformat() if ch.updated_at else None}


def cap_nhat_cau_hinh(loai, data, nguoi=''):
    ch = cau_hinh(loai)

    def so(key, nho_nhat):
        if key not in data:
            return getattr(ch, key)
        try:
            v = int(str(data.get(key)).replace('.', '').replace(',', '').strip() or 0)
        except ValueError:
            raise BoiDuongError('Học phí, sĩ số phải là số nguyên.')
        if v < nho_nhat:
            raise BoiDuongError('Học phí, sĩ số không được âm; sĩ số phải từ 1 trở lên.')
        return v

    def bat(key):
        if key not in data:
            return getattr(ch, key)
        return str(data.get(key)).lower() in ('1', 'true', 'on', 'yes')

    ch.hoc_phi = so('hoc_phi', 0)
    ch.si_so_toi_thieu = so('si_so_toi_thieu', 1)
    ch.si_so_toi_da = so('si_so_toi_da', 1)
    if ch.si_so_toi_da < ch.si_so_toi_thieu:
        raise BoiDuongError('Sĩ số tối đa mỗi lớp phải từ sĩ số tối thiểu trở lên.')
    ch.mo_dang_ky, ch.cho_truc_tiep, ch.cho_truc_tuyen = bat('mo_dang_ky'), bat('cho_truc_tiep'), bat('cho_truc_tuyen')
    if not (ch.cho_truc_tiep or ch.cho_truc_tuyen):
        raise BoiDuongError('Chọn ít nhất một hình thức học.')
    if 'huong_dan_nop_tien' in data:
        ch.huong_dan_nop_tien = (data.get('huong_dan_nop_tien') or '').strip()[:4000]
    if 'ten_mon' in data:
        ch.ten_mon = (data.get('ten_mon') or '').strip()[:255]
    ch.updated_by = nguoi
    ch.save()
    return ch


# ------------------------------------------------------------------ dữ liệu
def dang_ky_dict(dk):
    d = {'id': dk.id, 'ma_dang_ky': dk.ma_dang_ky, 'loai': dk.loai, 'loai_label': dk.get_loai_display(),
         'ma_sv': dk.ma_sv, 'ho_ten': dk.ho_ten, 'lop': dk.lop, 'khoa': dk.khoa, 'sdt': dk.sdt, 'email': dk.email,
         'hinh_thuc': dk.hinh_thuc, 'hinh_thuc_label': TEN_HINH_THUC.get(dk.hinh_thuc, ''), 'ghi_chu': dk.ghi_chu,
         'trang_thai': dk.trang_thai, 'trang_thai_label': dk.get_trang_thai_display(),
         'ngay_dang_ky': dk.ngay_dang_ky.isoformat() if dk.ngay_dang_ky else None,
         'ngay_doi_soat': dk.ngay_doi_soat.isoformat() if dk.ngay_doi_soat else None,
         'nguoi_doi_soat': dk.nguoi_doi_soat, 'ly_do': dk.ly_do, 'dot_id': dk.dot_id,
         'dot_ten': dk.dot.name if dk.dot_id else '', 'dot_status': dk.dot.status if dk.dot_id else '',
         'nhom': None}
    if dk.dot_id:
        hs = CampaignStudent.objects.filter(campaign_id=dk.dot_id, dang_ky=dk).select_related('registration__group').first()
        reg = getattr(hs, 'registration', None) if hs else None
        if reg:
            d['nhom'] = reg.group.group_code
    return d


def cho_xep(loai):
    """Danh sách chờ xếp lớp: chưa có lớp và không nằm trong đợt phân lớp nào."""
    return DangKyBoiDuong.objects.filter(loai=loai, trang_thai__in=DangKyBoiDuong.CON_HIEU_LUC, dot__isnull=True)


def canh_bao():
    """Theo từng loại lớp: số chờ xếp lớp (theo hình thức), đã / chưa đối soát, có đủ mở lớp không."""
    out = []
    for ch in tat_ca_cau_hinh():
        qs = cho_xep(ch.loai)
        theo = {r['hinh_thuc']: r['n'] for r in qs.values('hinh_thuc').annotate(n=Count('id'))}
        nop = {r['hinh_thuc']: r['n'] for r in qs.filter(trang_thai__in=DangKyBoiDuong.DA_NOP)
               .values('hinh_thuc').annotate(n=Count('id'))}
        hinh_thuc = [{'value': m, 'label': TEN_HINH_THUC[m], 'tong': theo.get(m, 0), 'da_doi_soat': nop.get(m, 0),
                      'du': theo.get(m, 0) >= ch.si_so_toi_thieu} for m, _ in LearningMode.choices if theo.get(m)]
        tong = sum(theo.values())
        out.append({'loai': ch.loai, 'loai_label': ch.get_loai_display(), 'si_so_toi_thieu': ch.si_so_toi_thieu,
                    'tong': tong, 'da_doi_soat': sum(nop.values()), 'chua_doi_soat': tong - sum(nop.values()),
                    'hinh_thuc': hinh_thuc, 'du': any(h['du'] for h in hinh_thuc), 'mo_dang_ky': ch.mo_dang_ky})
    return out


# ------------------------------------------------------------------ sinh viên
def _tao_dang_ky(ma_sv, data, can_bo=False):
    """Tạo một đăng ký "Đã đăng ký". Sinh viên: chỉ khi đang mở đăng ký, bắt buộc SĐT.
    Cán bộ nhập hộ (sinh viên đăng ký tại Trung tâm): được nhập cả khi đã đóng đăng ký trên Cổng, SĐT có thể để trống."""
    loai = data.get('loai')
    ch = cau_hinh(loai)
    ai = 'Sinh viên' if can_bo else 'Bạn'
    if not can_bo and not ch.mo_dang_ky:
        raise BoiDuongError(f'Trung tâm chưa mở đăng ký lớp bồi dưỡng {ch.get_loai_display()}.')
    if not re.fullmatch(r'\d{8,15}', ma_sv or ''):
        raise BoiDuongError('MSSV gồm 8–15 chữ số.')
    hinh_thuc = data.get('hinh_thuc') or ''
    if hinh_thuc not in ch.hinh_thuc:
        raise BoiDuongError('Chọn hình thức học.')
    if DangKyBoiDuong.objects.select_for_update().filter(loai=loai, ma_sv=ma_sv,
                                                         trang_thai__in=DangKyBoiDuong.CON_HIEU_LUC).exists():
        raise BoiDuongError(f'{ai} đã có đăng ký lớp bồi dưỡng {ch.get_loai_display()} đang chờ xếp lớp.')
    if not can_bo and DangKyBoiDuong.objects.filter(loai=loai, ma_sv=ma_sv, trang_thai=TT.DA_XEP_LOP).exists():
        raise BoiDuongError(f'Bạn đã được xếp lớp bồi dưỡng {ch.get_loai_display()}. Nếu cần học lại, '
                            'vui lòng liên hệ Trung tâm.')
    sdt_raw = (data.get('sdt') or '').strip()
    sdt = phone_for(sdt_raw) if sdt_raw else ''
    if sdt_raw and not sdt:
        raise BoiDuongError('Số điện thoại không hợp lệ.')
    if not sdt and not can_bo:
        raise BoiDuongError('Nhập số điện thoại hợp lệ để Trung tâm liên hệ.')
    ho_ten = ' '.join((data.get('ho_ten') or '').split())
    if not ho_ten:
        raise BoiDuongError('Thiếu họ tên.')
    try:
        dk = DangKyBoiDuong.objects.create(
            loai=loai, ma_sv=ma_sv, ho_ten=ho_ten[:255], lop=(data.get('lop') or '')[:100],
            khoa=(data.get('khoa') or '')[:50], sdt=sdt, email=(data.get('email') or '')[:254],
            hinh_thuc=hinh_thuc, ghi_chu=(data.get('ghi_chu') or '').strip()[:255])
    except IntegrityError:
        raise BoiDuongError(f'{ai} đã có đăng ký lớp bồi dưỡng {ch.get_loai_display()} đang chờ xếp lớp.')
    return dk


@transaction.atomic
def sinh_vien_dang_ky(ma_sv, data):
    return _tao_dang_ky(ma_sv, data)


@transaction.atomic
def can_bo_them(data):
    return _tao_dang_ky(re.sub(r'\s', '', str(data.get('ma_sv') or '')), data, can_bo=True)


@transaction.atomic
def sinh_vien_huy(ma_sv, dk_id):
    dk = DangKyBoiDuong.objects.select_for_update().filter(pk=dk_id, ma_sv=ma_sv).first()
    if not dk:
        raise BoiDuongError('Không tìm thấy đăng ký.')
    if dk.trang_thai != TT.DA_DANG_KY or dk.dot_id:
        raise BoiDuongError('Đăng ký đã được Trung tâm đối soát học phí; hãy liên hệ Trung tâm nếu muốn hủy.')
    dk.trang_thai = TT.HUY
    dk.ly_do = 'Sinh viên tự hủy'
    dk.save(update_fields=['trang_thai', 'ly_do', 'cap_nhat'])
    return dk


# ------------------------------------------------------------------ cán bộ: đổi trạng thái
CHUYEN = {   # trạng thái mới: các trạng thái được chuyển từ (chỉ khi chưa nằm trong đợt phân lớp)
    TT.DA_DOI_SOAT: (TT.DA_DANG_KY, TT.BAO_LUU),
    TT.DA_DANG_KY: (TT.DA_DOI_SOAT,),
    TT.BAO_LUU: (TT.DA_DOI_SOAT, TT.DA_XEP_LOP),
    TT.HUY: (TT.DA_DANG_KY, TT.DA_DOI_SOAT, TT.BAO_LUU),
}


@transaction.atomic
def doi_trang_thai(ids, trang_thai, nguoi='', ly_do=''):
    if trang_thai not in CHUYEN:
        raise BoiDuongError('Trạng thái không hợp lệ.')
    ok, bo_qua = 0, []
    now = timezone.now()
    for dk in DangKyBoiDuong.objects.select_for_update().filter(pk__in=list(ids or [])):
        if dk.trang_thai == trang_thai:
            continue
        if dk.trang_thai not in CHUYEN[trang_thai] or (dk.dot_id and dk.trang_thai != TT.DA_XEP_LOP):
            bo_qua.append(f'{dk.ma_dang_ky} ({dk.get_trang_thai_display()}'
                          + (', đang trong đợt phân lớp' if dk.dot_id else '') + ')')
            continue
        if trang_thai == TT.HUY and not ly_do:
            raise BoiDuongError('Nhập lý do hủy.')
        dk.trang_thai = trang_thai
        if trang_thai == TT.DA_DOI_SOAT and not dk.ngay_doi_soat:
            dk.ngay_doi_soat, dk.nguoi_doi_soat = now, nguoi
        if trang_thai == TT.DA_DANG_KY:
            dk.ngay_doi_soat, dk.nguoi_doi_soat = None, ''
        if trang_thai == TT.BAO_LUU:
            dk.dot = None
        if ly_do:
            dk.ly_do = ly_do[:255]
        try:
            with transaction.atomic():
                dk.save()
        except IntegrityError:
            bo_qua.append(f'{dk.ma_dang_ky} (sinh viên đã có đăng ký khác đang chờ xếp lớp)')
            continue
        ok += 1
    return ok, bo_qua


# ------------------------------------------------------------------ xuất / nhập file đối soát
COT = ['STT', 'Mã đăng ký', 'MSSV', 'Họ và tên', 'Lớp', 'Khóa', 'SĐT', 'Email', 'Hình thức học',
       'Ngày đăng ký', 'Trạng thái', 'Đã đối soát', 'Ghi chú của sinh viên', 'Ghi chú của cán bộ']


def xuat_cho_xep(loai):
    ch = cau_hinh(loai)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Danh sách chờ xếp lớp'
    ws.append(COT)
    bold, fill = Font(bold=True), PatternFill('solid', fgColor='D9E2F3')
    for c in ws[1]:
        c.font, c.fill, c.alignment = bold, fill, Alignment(horizontal='center', vertical='center', wrap_text=True)
    for i, dk in enumerate(cho_xep(loai).order_by('hinh_thuc', 'ngay_dang_ky', 'id'), 1):
        ws.append([i, dk.ma_dang_ky, dk.ma_sv, dk.ho_ten, dk.lop, dk.khoa, dk.sdt, dk.email,
                   TEN_HINH_THUC.get(dk.hinh_thuc, ''), timezone.localtime(dk.ngay_dang_ky).strftime('%d/%m/%Y %H:%M'),
                   dk.get_trang_thai_display(), 'x' if dk.trang_thai in DangKyBoiDuong.DA_NOP else '',
                   dk.ghi_chu, dk.ly_do])
    for col, w in zip(range(1, len(COT) + 1), (6, 12, 13, 26, 14, 8, 13, 28, 13, 17, 16, 12, 28, 24)):
        ws.column_dimensions[get_column_letter(col)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in (row[2], row[6]):
            c.number_format = '@'
    ws.freeze_panes = 'C2'
    hd = wb.create_sheet('Hướng dẫn')
    for line in (f'Danh sách chờ xếp lớp bồi dưỡng {ch.get_loai_display()} – xuất lúc '
                 f'{timezone.localtime():%H:%M %d/%m/%Y}',
                 '1. Đối chiếu từng dòng với sao kê ngân hàng (nội dung chuyển khoản: mã đăng ký + MSSV).',
                 '2. Sinh viên đã nộp đủ học phí: ghi x vào cột "Đã đối soát". Dòng đã có x là đã đối soát từ trước.',
                 '3. Không sửa cột Mã đăng ký, MSSV. Có thể xóa bớt dòng.',
                 '4. Lưu file rồi tải lên trang Đăng ký lớp bồi dưỡng > Tải lên file đã đối soát.'):
        hd.append([line])
    hd.column_dimensions['A'].width = 110
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


def _khong_dau(v):
    s = unicodedata.normalize('NFD', str(v or '').lower().replace('đ', 'd'))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).split())


DANH_DAU = {'x', 'co', 'c', '1', 'da', 'da nop', 'da doi soat', 'ok', 'yes', 'y', 'true', 'v', '✓', '✔'}


def xem_truoc_doi_soat(loai, f):
    """Đọc file đã đánh dấu. Mỗi dòng có dấu ở cột "Đã đối soát" được khớp theo Mã đăng ký, thiếu thì theo MSSV."""
    try:
        wb = load_workbook(f, read_only=True, data_only=True)
    except Exception:
        raise BoiDuongError('Không đọc được file. Hãy dùng file .xlsx đã tải từ phần mềm.')
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    header = col_ma = col_sv = col_dau = None
    for i, r in enumerate(rows[:20]):
        keys = [_khong_dau(x) for x in r]
        if 'da doi soat' in keys and ('ma dang ky' in keys or 'mssv' in keys):
            header, col_dau = i, keys.index('da doi soat')
            col_ma = keys.index('ma dang ky') if 'ma dang ky' in keys else None
            col_sv = keys.index('mssv') if 'mssv' in keys else None
            break
    if header is None:
        raise BoiDuongError('File thiếu cột "Mã đăng ký" / "MSSV" và "Đã đối soát". Hãy dùng file tải từ phần mềm.')
    tien_to = 'TH' if loai == 'CDR_TH' else 'NN'
    items, ids, dem = [], [], {'se_doi_soat': 0, 'da_doi_soat': 0, 'khong_hop_le': 0, 'khong_tim_thay': 0}
    bo_trong = 0
    for n, r in enumerate(rows[header + 1:], header + 2):
        dau = _khong_dau(r[col_dau]) if col_dau < len(r) else ''
        ma = str(r[col_ma]).strip().upper() if col_ma is not None and col_ma < len(r) and r[col_ma] else ''
        sv = re.sub(r'\D', '', str(r[col_sv] or '')) if col_sv is not None and col_sv < len(r) else ''
        if not (ma or sv):
            continue
        if dau not in DANH_DAU:
            bo_trong += 1
            continue
        dk = None
        m = re.fullmatch(rf'{tien_to}0*(\d+)', ma)
        if m:
            dk = DangKyBoiDuong.objects.filter(pk=int(m.group(1)), loai=loai).first()
            if dk and sv and dk.ma_sv != sv:
                dk = None
        if dk is None and sv:
            dk = cho_xep(loai).filter(ma_sv=sv).first()
        if dk is None:
            kq = 'khong_tim_thay'
        elif dk.trang_thai == TT.DA_DANG_KY and not dk.dot_id:
            kq = 'se_doi_soat'
            ids.append(dk.id)
        elif dk.trang_thai in DangKyBoiDuong.DA_NOP and not dk.dot_id:
            kq = 'da_doi_soat'
        else:
            kq = 'khong_hop_le'
        dem[kq] += 1
        items.append({'dong': n, 'ma_dang_ky': dk.ma_dang_ky if dk else ma, 'ma_sv': dk.ma_sv if dk else sv,
                      'ho_ten': dk.ho_ten if dk else '', 'trang_thai': dk.get_trang_thai_display() if dk else '',
                      'ket_qua': kq, 'id': dk.id if dk else None})
    ids = list(dict.fromkeys(ids))
    return {'items': items, 'dem': dem, 'ids': ids, 'bo_trong': bo_trong}


# ------------------------------------------------------------------ phân lớp
@transaction.atomic
def tao_dot_phan_lop(loai, data, nguoi=''):
    ch = cau_hinh(loai)
    hinh_thuc = [m for m in (data.get('hinh_thuc') or ch.hinh_thuc) if m in LearningMode.values]
    qs = cho_xep(loai).select_for_update().filter(trang_thai__in=DangKyBoiDuong.DA_NOP, hinh_thuc__in=hinh_thuc)
    ids = data.get('ids')
    if ids:
        qs = qs.filter(pk__in=list(ids))
    ds = list(qs.order_by('hinh_thuc', 'ngay_dang_ky', 'id'))
    if not ds:
        raise BoiDuongError('Chưa có sinh viên đã đối soát (hoặc bảo lưu) phù hợp để phân lớp.')
    ten = (data.get('ten') or '').strip() or f'Phân lớp {ch.get_loai_display()} {timezone.localtime():%m/%Y}'
    c = Campaign.objects.create(name=ten[:200], loai=loai, mode_based=True, status=Campaign.Status.DRAFT,
                                semester=(data.get('semester') or '')[:50],
                                academic_year=(data.get('academic_year') or '')[:50],
                                start_at=data.get('start_at'), end_at=data.get('end_at'), created_by=nguoi)
    so = 0
    nhom = []
    for m, _ in LearningMode.choices:
        n = sum(1 for dk in ds if dk.hinh_thuc == m)
        if not n:
            continue
        for _ in range(max(math.ceil(n / ch.si_so_toi_da), 1)):
            so += 1
            g = ClassGroup.objects.create(campaign=c, group_code=f'{so:02d}', learning_mode=m, capacity=ch.si_so_toi_da,
                                          subject_name=ch.ten_mon or TEN_MON_MAC_DINH[loai], active=False)
            nhom.append(g.group_code)
    CampaignStudent.objects.bulk_create([CampaignStudent(
        campaign=c, student_code=dk.ma_sv, full_name=dk.ho_ten, phone=dk.sdt, learning_mode=dk.hinh_thuc,
        cohort=dk.khoa, administrative_class=dk.lop, tuition='Đã nộp',
        deferral='Bảo lưu học phí' if dk.trang_thai == TT.BAO_LUU else '', note=dk.ghi_chu[:255], dang_ky=dk)
        for dk in ds])
    DangKyBoiDuong.objects.filter(pk__in=[dk.pk for dk in ds]).update(dot=c, cap_nhat=timezone.now())
    return c, len(ds), nhom


def tra_ve_danh_sach_cho(campaign_student):
    """Xoá hồ sơ khỏi đợt phân lớp: đăng ký trở lại danh sách chờ (trạng thái giữ nguyên)."""
    if campaign_student.dang_ky_id:
        DangKyBoiDuong.objects.filter(pk=campaign_student.dang_ky_id, dot=campaign_student.campaign_id).update(
            dot=None, cap_nhat=timezone.now())


@transaction.atomic
def ket_thuc_phan_lop(campaign_id, nguoi=''):
    c = Campaign.objects.select_for_update().get(pk=campaign_id)
    if not c.loai:
        raise BoiDuongError('Chỉ đợt phân lớp bồi dưỡng chuẩn đầu ra mới có bước kết thúc phân lớp.')
    if c.phan_lop_xong:
        raise BoiDuongError('Đợt đã kết thúc phân lớp.')
    if c.status in (Campaign.Status.OPEN, Campaign.Status.SCHEDULED):
        raise BoiDuongError('Đóng đăng ký trước khi kết thúc phân lớp.')
    now = timezone.now()
    xep = bao_luu = 0
    co_nhom = set(Registration.objects.filter(student__campaign=c).values_list('student_id', flat=True))
    for hs in c.students.select_related('dang_ky'):
        dk = hs.dang_ky
        if hs.pk in co_nhom:
            if dk:
                dk.trang_thai, dk.cap_nhat = TT.DA_XEP_LOP, now
                dk.save(update_fields=['trang_thai', 'cap_nhat'])
            xep += 1
        else:
            if dk:
                dk.trang_thai, dk.dot = TT.BAO_LUU, None
                dk.ly_do = (f'Chưa có lớp ở {c.name}')[:255]
                dk.save(update_fields=['trang_thai', 'dot', 'ly_do', 'cap_nhat'])
            hs.delete()
            bao_luu += 1
    # Đăng ký còn gắn đợt nhưng hồ sơ đã bị xoá khỏi đợt.
    for dk in DangKyBoiDuong.objects.select_for_update().filter(dot=c):
        if dk.trang_thai != TT.DA_XEP_LOP:
            dk.trang_thai, dk.dot = (TT.BAO_LUU if dk.trang_thai in DangKyBoiDuong.DA_NOP else dk.trang_thai), None
            dk.save(update_fields=['trang_thai', 'dot', 'cap_nhat'])
    c.phan_lop_xong = True
    c.save(update_fields=['phan_lop_xong', 'updated_at'])
    return xep, bao_luu
