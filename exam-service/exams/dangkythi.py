# -*- coding: utf-8 -*-
"""Nghiệp vụ đăng ký dự thi chuẩn đầu ra (CĐR CNTT, CĐR Ngoại ngữ) – thay form Google Forms.

Luồng:
  1. Cán bộ mở đăng ký cho từng đợt thi CĐR: hạn đăng ký, lệ phí, hướng dẫn nộp lệ phí (tài khoản Nhà trường).
  2. Sinh viên CHƯA ĐẠT môn đó đăng ký trên Cổng (Gateway kiểm tra kết quả CĐR trước khi gọi) -> "Chờ nộp lệ phí",
     có mã đăng ký DTxxxxx để ghi trong nội dung chuyển khoản. Tự hủy được khi chưa đối soát và chưa hết hạn.
  3. Sinh viên quét mã VietQR (tài khoản Nhà trường, đúng số tiền, nội dung "DTxxxxx MSSV") để chuyển khoản.
  4. Đối chiếu: cán bộ tải file sao kê -> phần mềm tự tìm mã đăng ký trong nội dung, so số tiền -> xem trước -> xác nhận.
     Khi Nhà trường ký API báo có với ngân hàng: ngân hàng gọi /api/dangkythi/bao-co/ và phần mềm tự xác nhận.
     Cách cũ vẫn dùng được: tải danh sách, đánh x cột "Đã đối soát", tải lên.
  5. Hủy sau khi đã nộp: trong hạn hoàn tiền -> "Chờ hoàn lệ phí" -> Phòng Tài chính – Kế toán hoàn về tài khoản đã
     chuyển -> cán bộ đánh dấu "Đã hoàn lệ phí". Phần mềm không thu số tài khoản của sinh viên.
  6. Xuất danh sách dự thi (đã nộp lệ phí) để xếp ca, phòng thi.
"""
import hashlib
import numbers
import re
import unicodedata
from io import BytesIO

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import CauHinhLePhi, DangKyThi as DK, DotThi, GiaoDichLePhi

TT = DK.TrangThai
LOAI_DK = ('CDR_TH', 'CDR_NN')
TEN_MON = {'CDR_TH': 'CĐR Công nghệ thông tin', 'CDR_NN': 'CĐR Ngoại ngữ'}
TEN_TT = dict(TT.choices)
HUONG_DAN_MAC_DINH = ('Quét mã QR để chuyển đúng tài khoản của Nhà trường, đúng số tiền và nội dung. Nếu chuyển khoản '
                      'thủ công, ghi nội dung đúng như trên (mã đăng ký và MSSV) để phần mềm tự đối chiếu.')
# Trạng thái đích -> trạng thái nguồn được phép (cán bộ)
DUOC_CHUYEN = {
    TT.DA_DOI_SOAT: {TT.DA_DANG_KY, TT.CHO_HOAN_TIEN},   # xác nhận nộp / sinh viên rút yêu cầu hoàn
    TT.DA_DANG_KY: {TT.DA_DOI_SOAT, TT.HUY},             # sửa xác nhận nhầm / mở lại
    TT.CHO_HOAN_TIEN: {TT.DA_DOI_SOAT},
    TT.DA_HOAN_TIEN: {TT.CHO_HOAN_TIEN},
    TT.HUY: {TT.DA_DANG_KY, TT.DA_DOI_SOAT},             # đã nộp mà hủy ở đây = hủy KHÔNG hoàn lệ phí
}
NGAN_HANG = {'970418': 'BIDV', '970436': 'Vietcombank', '970415': 'VietinBank', '970405': 'Agribank',
             '970407': 'Techcombank', '970422': 'MB', '970416': 'ACB', '970432': 'VPBank', '970403': 'Sacombank',
             '970423': 'TPBank'}
MAX_FILE_MB = 5


class DangKyThiError(Exception):
    pass


# ------------------------------------------------------------------ tiện ích
def _chuoi(v, n):
    return ' '.join(str(v or '').split())[:n]


def _gio(dt):
    return timezone.localtime(dt).strftime('%H:%M %d/%m/%Y') if dt else ''


def _ngay(d):
    return d.strftime('%d/%m/%Y') if d else ''


def _tien(n):
    return f'{n:,}'.replace(',', '.') + ' đồng' if n else ''


def _khong_dau(v):
    s = unicodedata.normalize('NFD', str(v or '').lower().replace('đ', 'd'))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).split())


# ------------------------------------------------------------------ tài khoản nhận lệ phí, mã VietQR
def _crc16(data):
    """CRC-16/CCITT-FALSE (chuẩn EMVCo dùng cho VietQR)."""
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def _tlv(tag, val):
    return f'{tag}{len(val):02d}{val}'


def vietqr(bin_nh, so_tk, so_tien, noi_dung):
    """Chuỗi VietQR (NAPAS, chuyển khoản nhanh 24/7 tới tài khoản) có số tiền và nội dung cố định."""
    tk = _tlv('00', bin_nh) + _tlv('01', so_tk)
    mai = _tlv('00', 'A000000727') + _tlv('01', tk) + _tlv('02', 'QRIBFTTA')
    s = (_tlv('00', '01') + _tlv('01', '12') + _tlv('38', mai) + _tlv('53', '704') +
         (_tlv('54', str(int(so_tien))) if so_tien else '') + _tlv('58', 'VN') + _tlv('62', _tlv('08', noi_dung)) +
         '6304')
    return s + f'{_crc16(s.encode("ascii")):04X}'


def noi_dung_ck(dk):
    return f'{dk.ma_dang_ky} {dk.ma_sv}'


def tai_khoan_dict(ch=None):
    ch = ch or CauHinhLePhi.lay()
    return {'ngan_hang_bin': ch.ngan_hang_bin, 'ngan_hang': NGAN_HANG.get(ch.ngan_hang_bin, ch.ngan_hang_bin),
            'so_tai_khoan': ch.so_tai_khoan, 'ten_tai_khoan': ch.ten_tai_khoan,
            'du': bool(ch.ngan_hang_bin and ch.so_tai_khoan), 'nguoi_cap_nhat': ch.nguoi_cap_nhat,
            'cac_ngan_hang': [{'bin': k, 'ten': v} for k, v in NGAN_HANG.items()]}


def cap_nhat_tai_khoan(data, nguoi):
    ch = CauHinhLePhi.lay()
    bin_nh = re.sub(r'\D', '', str(data.get('ngan_hang_bin') or ''))
    so_tk = re.sub(r'[^0-9A-Za-z]', '', str(data.get('so_tai_khoan') or ''))
    if bin_nh and bin_nh not in NGAN_HANG:
        raise DangKyThiError('Chọn ngân hàng trong danh sách.')
    if so_tk and not (4 <= len(so_tk) <= 19):
        raise DangKyThiError('Số tài khoản không hợp lệ.')
    ch.ngan_hang_bin, ch.so_tai_khoan = bin_nh, so_tk
    ch.ten_tai_khoan = _chuoi(data.get('ten_tai_khoan'), 120).upper()
    ch.nguoi_cap_nhat = nguoi or ch.nguoi_cap_nhat
    ch.save()
    return ch


def han_hoan(dot):
    return dot.han_hoan_tien or dot.han_dang_ky


def dang_mo(dot, now=None):
    if not dot.mo_dang_ky or dot.loai not in LOAI_DK:
        return False
    return dot.han_dang_ky is None or (now or timezone.now()) <= dot.han_dang_ky


def lay_dot(dot_id):
    dot = DotThi.objects.filter(pk=dot_id).first()
    if not dot:
        raise DangKyThiError('Không tìm thấy đợt thi.')
    if dot.loai not in LOAI_DK:
        raise DangKyThiError('Chỉ đợt kiểm tra CĐR CNTT / CĐR Ngoại ngữ mới có đăng ký dự thi trên Cổng.')
    return dot


def dot_dict(dot, dem=None):
    d = {'id': dot.id, 'ma_dot': dot.ma_dot, 'ten_dot': dot.ten_dot, 'loai': dot.loai,
         'mon': TEN_MON.get(dot.loai, dot.get_loai_display()), 'cdr': 'th' if dot.loai == 'CDR_TH' else 'nn',
         'thi_thu': dot.thi_thu, 'ngay_bat_dau': _ngay(dot.ngay_bat_dau), 'ngay_ket_thuc': _ngay(dot.ngay_ket_thuc),
         'mo_dang_ky': dot.mo_dang_ky, 'dang_mo': dang_mo(dot),
         'han_dang_ky': timezone.localtime(dot.han_dang_ky).strftime('%Y-%m-%dT%H:%M') if dot.han_dang_ky else '',
         'han_dang_ky_text': _gio(dot.han_dang_ky), 'le_phi': dot.le_phi, 'le_phi_text': _tien(dot.le_phi),
         'huong_dan_nop_tien': dot.huong_dan_nop_tien or HUONG_DAN_MAC_DINH,
         'han_hoan_tien': timezone.localtime(dot.han_hoan_tien).strftime('%Y-%m-%dT%H:%M') if dot.han_hoan_tien else '',
         'han_hoan_text': _gio(han_hoan(dot))}
    if dem is not None:
        d['dem'] = dem
    return d


def _dem(dot):
    d = {r['trang_thai']: r['n'] for r in DK.objects.filter(dot=dot).values('trang_thai').annotate(n=Count('id'))}
    d['ALL'] = sum(d.values())
    return d


def dang_ky_dict(dk, kem_dot=False):
    d = {'id': dk.id, 'ma_dang_ky': dk.ma_dang_ky, 'dot_id': dk.dot_id, 'sinh_vien_id': dk.sinh_vien_id,
         'ma_sv': dk.ma_sv, 'ho_ten': dk.ho_ten, 'ngay_sinh': dk.ngay_sinh.isoformat() if dk.ngay_sinh else None,
         'ngay_sinh_text': _ngay(dk.ngay_sinh), 'lop': dk.lop, 'khoa': dk.khoa, 'sdt': dk.sdt, 'email': dk.email,
         'ghi_chu': dk.ghi_chu, 'trang_thai': dk.trang_thai, 'trang_thai_label': dk.get_trang_thai_display(),
         'ly_do': dk.ly_do, 'nguoi_tao': dk.nguoi_tao, 'nguoi_doi_soat': dk.nguoi_doi_soat,
         'ngay_doi_soat_text': _gio(dk.ngay_doi_soat), 'ngay_dang_ky_text': _gio(dk.ngay_dang_ky),
         'so_tien_da_nop': dk.so_tien_da_nop, 'so_tien_da_nop_text': _tien(dk.so_tien_da_nop),
         'ma_giao_dich': dk.ma_giao_dich, 'so_tien_hoan_text': _tien(dk.so_tien_hoan),
         'ngay_yeu_cau_hoan_text': _gio(dk.ngay_yeu_cau_hoan), 'ngay_hoan_text': _gio(dk.ngay_hoan),
         'nguoi_hoan': dk.nguoi_hoan, 'noi_dung_ck': noi_dung_ck(dk)}
    if kem_dot:
        now = timezone.now()
        d['dot'] = dot_dict(dk.dot)
        d['huy_duoc'] = dk.trang_thai == TT.DA_DANG_KY and (dk.dot.han_dang_ky is None or now <= dk.dot.han_dang_ky)
        d['hoan_duoc'] = dk.trang_thai == TT.DA_DOI_SOAT and (han_hoan(dk.dot) is None or now <= han_hoan(dk.dot))
    return d


def qr_cho(dk, tk=None):
    """Mã VietQR cho đăng ký đang chờ nộp lệ phí ('' nếu chưa nhập tài khoản hoặc lệ phí)."""
    tk = tk or CauHinhLePhi.lay()
    if dk.trang_thai != TT.DA_DANG_KY or not (tk.ngan_hang_bin and tk.so_tai_khoan and dk.dot.le_phi):
        return ''
    return vietqr(tk.ngan_hang_bin, tk.so_tai_khoan, dk.dot.le_phi, noi_dung_ck(dk))


# ------------------------------------------------------------------ cấu hình đợt
def _thoi_diem(raw, ten):
    raw = str(raw or '').strip()
    if not raw:
        return None
    if len(raw) == 10 and parse_date(raw):                 # chỉ có ngày -> hết ngày đó
        raw = f'{raw}T23:59'
    dt = parse_datetime(raw)
    if dt is None:
        raise DangKyThiError(f'{ten} không hợp lệ.')
    return timezone.make_aware(dt) if timezone.is_naive(dt) else dt


def cap_nhat_cau_hinh(dot_id, data):
    dot = lay_dot(dot_id)
    if 'mo_dang_ky' in data:
        dot.mo_dang_ky = str(data.get('mo_dang_ky')).lower() in ('1', 'true', 'on', 'yes')
    if 'han_dang_ky' in data:
        dot.han_dang_ky = _thoi_diem(data.get('han_dang_ky'), 'Hạn đăng ký')
    if 'han_hoan_tien' in data:
        dot.han_hoan_tien = _thoi_diem(data.get('han_hoan_tien'), 'Hạn hoàn lệ phí')
    if 'le_phi' in data:
        so = re.sub(r'\D', '', str(data.get('le_phi') or ''))
        dot.le_phi = int(so) if so else None
        if dot.le_phi is not None and dot.le_phi > 100_000_000:
            raise DangKyThiError('Lệ phí không hợp lệ.')
    if 'huong_dan_nop_tien' in data:
        dot.huong_dan_nop_tien = str(data.get('huong_dan_nop_tien') or '').strip()[:4000]
    dot.save(update_fields=['mo_dang_ky', 'han_dang_ky', 'han_hoan_tien', 'le_phi', 'huong_dan_nop_tien'])
    return dot


def cac_dot():
    """Đợt CĐR cho trang cán bộ (mới nhất trước) kèm số đăng ký theo trạng thái."""
    dots = list(DotThi.objects.filter(loai__in=LOAI_DK).order_by('-ngay_bat_dau', '-id')[:60])
    dem = {}
    for r in DK.objects.filter(dot__in=dots).values('dot_id', 'trang_thai').annotate(n=Count('id')):
        dem.setdefault(r['dot_id'], {})[r['trang_thai']] = r['n']
    return [dot_dict(d, dem.get(d.id, {})) for d in dots]


# ------------------------------------------------------------------ tạo, hủy đăng ký
def _tao(dot, ma_sv, data, nguoi_tao=''):
    ma_sv = ''.join(str(ma_sv or '').split())
    if not ma_sv.isdigit() or len(ma_sv) > 20:
        raise DangKyThiError('MSSV không hợp lệ.')
    ho_ten = _chuoi(data.get('ho_ten'), 150)
    if not ho_ten:
        raise DangKyThiError('Thiếu họ tên sinh viên.')
    cu = DK.objects.filter(dot=dot, ma_sv=ma_sv, trang_thai__in=DK.CON_HIEU_LUC).first()
    if cu:
        raise DangKyThiError(f'{ho_ten} ({ma_sv}) đã đăng ký đợt này – mã {cu.ma_dang_ky}, trạng thái '
                             f'"{cu.get_trang_thai_display()}".')
    khac = DK.objects.filter(ma_sv=ma_sv, trang_thai__in=DK.CON_HIEU_LUC, dot__loai=dot.loai,
                             dot__ngay_ket_thuc__gte=timezone.localdate()).exclude(dot=dot).select_related('dot').first()
    if khac:
        raise DangKyThiError(f'{ho_ten} ({ma_sv}) đang có đăng ký {TEN_MON[dot.loai]} ở "{khac.dot.ten_dot}" '
                             f'(mã {khac.ma_dang_ky}). Hủy đăng ký đó trước nếu muốn đổi đợt.')
    sv_id = data.get('sinh_vien_id')
    try:
        with transaction.atomic():
            return DK.objects.create(
                dot=dot, ma_sv=ma_sv, ho_ten=ho_ten, ngay_sinh=parse_date(str(data.get('ngay_sinh') or '')[:10] or 'x'),
                lop=_chuoi(data.get('lop'), 50), khoa=_chuoi(data.get('khoa'), 20),
                sdt=''.join(c for c in str(data.get('sdt') or '') if c.isdigit() or c == '+')[:20],
                email=_chuoi(data.get('email'), 150), ghi_chu=_chuoi(data.get('ghi_chu'), 255),
                sinh_vien_id=int(sv_id) if str(sv_id or '').isdigit() else None, nguoi_tao=_chuoi(nguoi_tao, 150))
    except IntegrityError:
        raise DangKyThiError('Đăng ký này vừa được ghi nhận, vui lòng tải lại trang.')


def sinh_vien_dang_ky(dot_id, ma_sv, data):
    dot = lay_dot(dot_id)
    if not dang_mo(dot):
        raise DangKyThiError(f'Đợt "{dot.ten_dot}" không còn nhận đăng ký.')
    if not str(data.get('sdt') or '').strip():
        raise DangKyThiError('Nhập số điện thoại để Trung tâm liên hệ khi cần.')
    return _tao(dot, ma_sv, data)


def can_bo_them(dot_id, data, nguoi):
    """Nhập hộ cho sinh viên đăng ký tại Trung tâm – được cả khi đã đóng / hết hạn đăng ký trên Cổng."""
    return _tao(lay_dot(dot_id), data.get('ma_sv'), data, nguoi_tao=nguoi or 'cán bộ')


def sinh_vien_huy(ma_sv, dk_id):
    """Chưa nộp lệ phí: hủy (trước hạn đăng ký). Đã nộp: trong hạn hoàn tiền -> Chờ hoàn lệ phí."""
    dk = DK.objects.select_related('dot').filter(pk=dk_id, ma_sv=ma_sv).first()
    if not dk:
        raise DangKyThiError('Không tìm thấy đăng ký.')
    now = timezone.now()
    if dk.trang_thai == TT.DA_DANG_KY:
        if dk.dot.han_dang_ky and now > dk.dot.han_dang_ky:
            raise DangKyThiError('Đã hết hạn đăng ký của đợt này, không tự hủy được. Liên hệ Trung tâm.')
        dk.trang_thai, dk.ly_do = TT.HUY, 'Sinh viên tự hủy'
        dk.save(update_fields=['trang_thai', 'ly_do', 'ngay_cap_nhat'])
        return dk
    if dk.trang_thai == TT.DA_DOI_SOAT:
        han = han_hoan(dk.dot)
        if han and now > han:
            raise DangKyThiError('Đã quá hạn hủy để được hoàn lệ phí của đợt này. Liên hệ Trung tâm nếu cần.')
        dk.trang_thai, dk.ngay_yeu_cau_hoan = TT.CHO_HOAN_TIEN, now
        dk.ly_do = 'Sinh viên hủy, đề nghị hoàn lệ phí'
        dk.save(update_fields=['trang_thai', 'ngay_yeu_cau_hoan', 'ly_do', 'ngay_cap_nhat'])
        return dk
    raise DangKyThiError(f'{dk.ma_dang_ky} đang ở trạng thái "{dk.get_trang_thai_display()}", không hủy được.')


def sv_tong_quan(ma_sv):
    mo = [d for d in DotThi.objects.filter(loai__in=LOAI_DK, mo_dang_ky=True).order_by('ngay_bat_dau', 'id')
          if dang_mo(d)]
    regs = DK.objects.filter(ma_sv=ma_sv).select_related('dot').order_by('-ngay_dang_ky', '-id')[:30]
    tk = CauHinhLePhi.lay()
    ds = []
    for x in regs:
        d = dang_ky_dict(x, kem_dot=True)
        d['qr'] = qr_cho(x, tk)
        ds.append(d)
    return {'dot_mo': [dot_dict(d) for d in mo], 'dang_ky': ds, 'tai_khoan': tai_khoan_dict(tk)}


# ------------------------------------------------------------------ danh sách, đổi trạng thái
def loc(dot, params):
    qs = DK.objects.filter(dot=dot)
    q = ' '.join(str(params.get('q') or '').split())[:100]
    if q:
        f = Q(ma_sv__icontains=q) | Q(ho_ten__icontains=q) | Q(lop__icontains=q) | Q(sdt__icontains=q)
        code = q.upper()
        if code.startswith('DT') and code[2:].isdigit():
            f |= Q(pk=int(code[2:]))
        qs = qs.filter(f)
    tt = params.get('trang_thai') or ''
    if tt in TEN_TT:
        qs = qs.filter(trang_thai=tt)
    return qs


def danh_sach(dot_id, params):
    dot = lay_dot(dot_id)
    qs = loc(dot, params)
    return {'dot': dot_dict(dot, _dem(dot)), 'tong': qs.count(),
            'rows': [dang_ky_dict(x) for x in qs.order_by('trang_thai', 'lop', 'ma_sv')[:5000]]}


def doi_trang_thai(qs, trang_thai, nguoi, ly_do='', so_tien_hoan=None):
    if trang_thai not in DUOC_CHUYEN:
        raise DangKyThiError('Trạng thái không hợp lệ.')
    ly_do = _chuoi(ly_do, 255)
    if trang_thai == TT.HUY and not ly_do:
        raise DangKyThiError('Nhập lý do hủy.')
    hoan = None
    if str(so_tien_hoan or '').strip():
        so = re.sub(r'\D', '', str(so_tien_hoan))
        hoan = int(so) if so else None
    ok, bo_qua, now = 0, [], timezone.now()
    for dk in qs.select_related('dot').order_by('id')[:5000]:
        if dk.trang_thai == trang_thai:
            continue
        if dk.trang_thai not in DUOC_CHUYEN[trang_thai]:
            bo_qua.append(f'{dk.ma_dang_ky} ({dk.get_trang_thai_display()})')
            continue
        if trang_thai in DK.CON_HIEU_LUC and dk.trang_thai not in DK.CON_HIEU_LUC and DK.objects.filter(
                dot_id=dk.dot_id, ma_sv=dk.ma_sv, trang_thai__in=DK.CON_HIEU_LUC).exclude(pk=dk.pk).exists():
            bo_qua.append(f'{dk.ma_dang_ky} (đã có đăng ký khác trong đợt)')
            continue
        cu = dk.trang_thai
        dk.trang_thai = trang_thai
        if trang_thai == TT.DA_DOI_SOAT and cu == TT.DA_DANG_KY:
            dk.ngay_doi_soat, dk.nguoi_doi_soat = now, nguoi or dk.nguoi_doi_soat
            dk.so_tien_da_nop = dk.so_tien_da_nop or dk.dot.le_phi
        elif trang_thai == TT.DA_DOI_SOAT:                       # rút yêu cầu hoàn
            dk.ngay_yeu_cau_hoan = None
        elif trang_thai == TT.DA_DANG_KY:                        # xác nhận nhầm / mở lại
            dk.ngay_doi_soat, dk.nguoi_doi_soat, dk.so_tien_da_nop, dk.ma_giao_dich = None, '', None, ''
        elif trang_thai == TT.CHO_HOAN_TIEN:
            dk.ngay_yeu_cau_hoan = now
        elif trang_thai == TT.DA_HOAN_TIEN:
            dk.ngay_hoan, dk.nguoi_hoan = now, nguoi or dk.nguoi_hoan
            dk.so_tien_hoan = hoan if hoan is not None else (dk.so_tien_da_nop or dk.dot.le_phi)
        if ly_do or trang_thai == TT.HUY:
            dk.ly_do = ly_do
        elif cu == TT.HUY:
            dk.ly_do = ''
        dk.save()
        ok += 1
    return ok, bo_qua


# ------------------------------------------------------------------ đối chiếu giao dịch (sao kê / báo có)
def _so_tien(v):
    if v is None or v == '':
        return 0
    if isinstance(v, numbers.Number) and not isinstance(v, bool):
        return max(int(round(float(v))), 0) if v == v else 0          # v == v: bỏ NaN
    s = re.sub(r'[^\d,.\-]', '', str(v))
    if not s or s.startswith('-'):
        return 0
    if re.fullmatch(r'\d{1,3}([.,]\d{3})+', s):
        return int(re.sub(r'[.,]', '', s))
    m = re.fullmatch(r'([\d.,]*?)[.,](\d{1,2})', s)
    if m:
        s = m.group(1)
    so = re.sub(r'\D', '', s)
    return int(so) if so else 0


def tim_dang_ky(noi_dung):
    """Tìm đăng ký theo mã DTxxxxx trong nội dung chuyển khoản (ngân hàng có thể bỏ dấu cách); không có thì theo MSSV
    của một đăng ký đang chờ nộp. Trả DangKyThi hoặc None."""
    txt = _khong_dau(noi_dung).upper()
    so = re.sub(r'\D', ' ', txt)
    ung_vien = {int(x) for x in re.findall(r'DT\s?(\d{5})', txt)} | {int(x) for x in re.findall(r'DT\s?(\d{6})', txt)}
    if ung_vien:
        ds = list(DK.objects.select_related('dot').filter(pk__in=ung_vien))
        co_mssv = [d for d in ds if d.ma_sv in txt.replace(' ', '')]
        if co_mssv:
            return co_mssv[0]
        if len(ds) == 1:
            return ds[0]
    cac_so = {x for x in so.split() if len(x) >= 8}
    if cac_so:
        ds = list(DK.objects.select_related('dot').filter(ma_sv__in=cac_so, trang_thai=TT.DA_DANG_KY))
        if len(ds) == 1:
            return ds[0]
    return None


def _ma_gd(ma, thoi_gian, so_tien, noi_dung):
    ma = _chuoi(ma, 60)
    if ma:
        return ma
    return 'SK-' + hashlib.sha1(f'{thoi_gian}|{so_tien}|{noi_dung}'.encode()).hexdigest()[:16]


def phan_loai(gd):
    """gd: {ma_giao_dich, so_tien, noi_dung, thoi_gian}. Trả (ket_qua, dang_ky)."""
    if GiaoDichLePhi.objects.filter(ma_giao_dich=gd['ma_giao_dich']).exists():
        return 'TRUNG', None
    dk = tim_dang_ky(gd['noi_dung'])
    if dk is None:
        return 'KHONG_KHOP', None
    if dk.trang_thai != TT.DA_DANG_KY:
        return 'DA_NOP', dk
    if dk.dot.le_phi and gd['so_tien'] < dk.dot.le_phi:
        return 'THIEU_TIEN', dk
    return 'KHOP', dk


@transaction.atomic
def ghi_nhan(gd, nguon, nguoi=''):
    """Áp dụng một giao dịch: KHOP -> Đã nộp lệ phí. Lưu giao dịch có liên quan (không lưu giao dịch không khớp)."""
    kq, dk = phan_loai(gd)
    if kq in ('TRUNG', 'KHONG_KHOP'):
        return kq, dk
    if kq == 'KHOP':
        dk = DK.objects.select_for_update().get(pk=dk.pk)
        if dk.trang_thai != TT.DA_DANG_KY:
            kq = 'DA_NOP'
        else:
            dk.trang_thai, dk.so_tien_da_nop, dk.ma_giao_dich = TT.DA_DOI_SOAT, gd['so_tien'], gd['ma_giao_dich']
            dk.ngay_doi_soat = timezone.now()
            dk.nguoi_doi_soat = 'Báo có ngân hàng' if nguon == 'API' else (f'{nguoi} (sao kê)' if nguoi else 'Sao kê')
            dk.save()
    GiaoDichLePhi.objects.create(ma_giao_dich=gd['ma_giao_dich'], so_tien=gd['so_tien'],
                                 noi_dung=_chuoi(gd['noi_dung'], 300), thoi_gian=_chuoi(gd.get('thoi_gian'), 40),
                                 nguon=nguon, ket_qua=kq, dang_ky=dk, nguoi_xu_ly=_chuoi(nguoi, 150))
    return kq, dk


TU_KHOA = {
    'noi_dung': ('noi dung', 'dien giai', 'mo ta', 'chi tiet', 'description', 'details', 'remark', 'narrative'),
    'so_tien': ('ghi co', 'credit', 'tien vao', 'phat sinh co', 'so tien co', 'so tien', 'amount'),
    'ma': ('so tham chieu', 'ma giao dich', 'so giao dich', 'so but toan', 'ma gd', 'so gd', 'reference', 'ref', 'so ct'),
    'thoi_gian': ('ngay giao dich', 'ngay gd', 'thoi gian', 'ngay hach toan', 'ngay', 'date'),
}


def doc_sao_ke(f):
    """Đọc file sao kê (.xlsx / .xls / .csv) -> danh sách giao dịch ghi có. Chỉ giữ dòng có tiền vào."""
    ten = (f.name or '').lower()
    if not ten.endswith(('.xlsx', '.xls', '.csv')):
        raise DangKyThiError('File sao kê phải là .xlsx, .xls hoặc .csv.')
    if f.size > MAX_FILE_MB * 2 * 1024 * 1024:
        raise DangKyThiError(f'File vượt quá {MAX_FILE_MB * 2} MB.')
    try:
        import pandas as pd
        if ten.endswith('.csv'):
            df = pd.read_csv(f, header=None, dtype=object, encoding='utf-8-sig', on_bad_lines='skip')
        else:
            df = pd.read_excel(f, header=None, dtype=object)
    except Exception:
        raise DangKyThiError('Không đọc được file sao kê.')
    rows = df.where(df.notna(), None).values.tolist()
    cot, header = {}, None
    for i, r in enumerate(rows[:40]):
        keys = [_khong_dau(x) for x in r]
        tim = {}
        for k, tu in TU_KHOA.items():
            for t in tu:                                  # ưu tiên từ khóa đứng trước (vd "ghi co" hơn "so tien")
                idx = next((j for j, x in enumerate(keys) if x and t in x and j not in tim.values()), None)
                if idx is not None:
                    tim[k] = idx
                    break
        if 'noi_dung' in tim and 'so_tien' in tim:
            header, cot = i, tim
            break
    co_tieu_de = header is not None
    if not co_tieu_de:                                  # file không có dòng tiêu đề -> đoán cột theo dữ liệu
        cot, header = _doan_cot(rows), -1
        if 'noi_dung' not in cot or 'so_tien' not in cot:
            raise DangKyThiError('Không nhận ra cột "Nội dung / Diễn giải" và "Số tiền ghi có" trong file sao kê.')
    out = []
    for r in rows[header + 1:]:
        def o(k):
            j = cot.get(k)
            return r[j] if j is not None and j < len(r) else None
        tien = _so_tien(o('so_tien'))
        nd = str(o('noi_dung') or '').strip()
        if tien <= 0 or not nd:
            continue
        tg = str(o('thoi_gian') or '').strip()[:40]
        out.append({'ma_giao_dich': _ma_gd(o('ma'), tg, tien, nd), 'so_tien': tien, 'noi_dung': nd[:300],
                    'thoi_gian': tg})
    ten_cot = {'noi_dung': 'Nội dung', 'so_tien': 'Số tiền', 'ma': 'Mã giao dịch', 'thoi_gian': 'Ngày'}
    mo_ta = ('Theo dòng tiêu đề: ' if co_tieu_de else 'File không có tiêu đề, phần mềm tự nhận diện: ') + ', '.join(
        f'{ten_cot[k]} = cột {get_column_letter(v + 1)}' for k, v in cot.items())
    return out, mo_ta


def _tien_mau(v):
    """Giá trị trông như số tiền: kiểu số, hoặc chữ dạng 1.635.300 / 1,635,300 (VND). SĐT dạng chữ không tính."""
    if isinstance(v, numbers.Number) and not isinstance(v, bool):
        return float(v) if v == v else None
    if isinstance(v, str) and re.fullmatch(r'\d{1,3}([.,]\d{3})+([.,]\d{1,2})?\s*(vnd|vnđ|đ)?', v.strip(), re.I):
        return float(_so_tien(v))
    return None


def _doan_cot(rows):
    """Đoán cột cho file sao kê không có tiêu đề: số tiền = cột số lặp lại nhiều nhất (lệ phí giống nhau), nội dung =
    cột chữ dài nhất, mã giao dịch = cột chữ-số không trùng, ngày = cột kiểu ngày."""
    mau = [r for r in rows if any(x not in (None, '') for x in r)][:300]
    if not mau:
        return {}
    so_cot = max(len(r) for r in mau)
    cot = {}
    diem_tien, dai, duy_nhat, ngay = {}, {}, {}, {}
    for j in range(so_cot):
        vals = [r[j] for r in mau if j < len(r) and r[j] not in (None, '')]
        if len(vals) < len(mau) * 0.6:                  # cột thưa (ghi chú, cột trống) không dùng để đoán
            continue
        so = [x for x in (_tien_mau(v) for v in vals) if x is not None and 1000 <= x < 1e9]
        if len(so) >= len(vals) * 0.6:
            pho_bien = max(so.count(x) for x in set(so))
            diem_tien[j] = pho_bien
        chu = [str(v) for v in vals if isinstance(v, str)]
        if len(chu) >= len(vals) * 0.6:
            dai[j] = sum(len(x) for x in chu) / len(chu)
            co_so = [x for x in chu if re.search(r'\d', x) and len(x) >= 6 and ' ' not in x.strip()]
            if len(co_so) >= len(chu) * 0.9 and len(set(co_so)) >= len(co_so) * 0.95:
                duy_nhat[j] = sum(len(x) for x in co_so) / len(co_so)
        if sum(1 for v in vals if hasattr(v, 'year')) >= len(vals) * 0.6:
            ngay[j] = 1
    if diem_tien:
        cot['so_tien'] = max(diem_tien, key=diem_tien.get)
    if dai:
        cot['noi_dung'] = max(dai, key=dai.get)
    ung = {j: v for j, v in duy_nhat.items() if j != cot.get('noi_dung')}
    if ung:
        cot['ma'] = max(ung, key=ung.get)
    if ngay:
        cot['thoi_gian'] = min(ngay)
    return cot


def xem_truoc_sao_ke(f):
    gds, mo_ta = doc_sao_ke(f)
    dem = {'KHOP': 0, 'THIEU_TIEN': 0, 'DA_NOP': 0, 'TRUNG': 0, 'KHONG_KHOP': 0}
    items, giu, da_thay = [], [], set()
    for gd in gds:
        kq, dk = ('TRUNG', None) if gd['ma_giao_dich'] in da_thay else phan_loai(gd)
        da_thay.add(gd['ma_giao_dich'])
        dem[kq] += 1
        lien_quan = dk is not None or re.search(r'DT\s?\d{5}', _khong_dau(gd['noi_dung']).upper())
        if kq in ('KHOP', 'THIEU_TIEN', 'DA_NOP') or (kq == 'KHONG_KHOP' and lien_quan):
            items.append({'ma_giao_dich': gd['ma_giao_dich'], 'so_tien_text': _tien(gd['so_tien']),
                          'noi_dung': gd['noi_dung'][:120], 'thoi_gian': gd['thoi_gian'], 'ket_qua': kq,
                          'ma_dang_ky': dk.ma_dang_ky if dk else '', 'ho_ten': dk.ho_ten if dk else '',
                          'ma_sv': dk.ma_sv if dk else '', 'dot': dk.dot.ten_dot if dk else '',
                          'le_phi_text': _tien(dk.dot.le_phi) if dk else ''})
        if kq in ('KHOP', 'THIEU_TIEN', 'DA_NOP'):
            giu.append(gd)
    # Giao dịch không liên quan (học phí, thu khác vào tài khoản Nhà trường) chỉ đếm, không hiện và không lưu
    return {'dem': dem, 'items': items, 'tong': len(gds), 'giao_dich': giu, 'cot': mo_ta}


def xac_nhan_sao_ke(gds, nguoi):
    dem = {'KHOP': 0, 'THIEU_TIEN': 0, 'DA_NOP': 0, 'TRUNG': 0, 'KHONG_KHOP': 0}
    for gd in gds[:5000]:
        try:
            g = {'ma_giao_dich': _chuoi(gd.get('ma_giao_dich'), 60), 'so_tien': _so_tien(gd.get('so_tien')),
                 'noi_dung': str(gd.get('noi_dung') or '')[:300], 'thoi_gian': _chuoi(gd.get('thoi_gian'), 40)}
        except AttributeError:
            continue
        if not g['ma_giao_dich'] or g['so_tien'] <= 0:
            continue
        kq, _ = ghi_nhan(g, 'SAO_KE', nguoi)
        dem[kq] += 1
    return dem


# ------------------------------------------------------------------ Excel
def _bang(ws, cot, rong):
    ws.append(cot)
    bold, fill = Font(bold=True), PatternFill('solid', fgColor='D9E2F3')
    for c in ws[1]:
        c.font, c.fill, c.alignment = bold, fill, Alignment(horizontal='center', vertical='center', wrap_text=True)
    for col, w in zip(range(1, len(cot) + 1), rong):
        ws.column_dimensions[get_column_letter(col)].width = w


def _xuat(wb):
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


COT_DS = ['STT', 'Mã đăng ký', 'MSSV', 'Họ và tên', 'Ngày sinh', 'Lớp', 'Khóa', 'SĐT', 'Email', 'Ngày đăng ký',
          'Trạng thái', 'Đã đối soát', 'Ghi chú của sinh viên', 'Ghi chú của cán bộ']


def xuat_doi_soat(dot_id):
    dot = lay_dot(dot_id)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Danh sách đăng ký'
    _bang(ws, COT_DS, (6, 12, 13, 26, 12, 14, 7, 13, 28, 17, 16, 12, 26, 24))
    qs = DK.objects.filter(dot=dot, trang_thai__in=DK.CON_HIEU_LUC).order_by('trang_thai', 'lop', 'ma_sv')
    for i, dk in enumerate(qs, 1):
        ws.append([i, dk.ma_dang_ky, dk.ma_sv, dk.ho_ten, _ngay(dk.ngay_sinh), dk.lop, dk.khoa, dk.sdt, dk.email,
                   _gio(dk.ngay_dang_ky), dk.get_trang_thai_display(), 'x' if dk.trang_thai == TT.DA_DOI_SOAT else '',
                   dk.ghi_chu, dk.ly_do])
    for row in ws.iter_rows(min_row=2):
        for c in (row[2], row[7]):
            c.number_format = '@'
    ws.freeze_panes = 'D2'
    hd = wb.create_sheet('Hướng dẫn')
    for line in (f'Đăng ký dự thi "{dot.ten_dot}" – xuất lúc {timezone.localtime():%H:%M %d/%m/%Y}',
                 f'Lệ phí: {_tien(dot.le_phi) or "chưa nhập"}. Nội dung chuyển khoản có Mã đăng ký (DTxxxxx) và MSSV.',
                 '1. Đối chiếu từng dòng với sao kê tài khoản của Nhà trường.',
                 '2. Sinh viên đã nộp đủ lệ phí: ghi x vào cột "Đã đối soát". Dòng đã có x là đã xác nhận từ trước.',
                 '3. Không sửa cột Mã đăng ký, MSSV. Có thể xóa bớt dòng.',
                 '4. Lưu file rồi tải lên trang Đăng ký thi CĐR > Tải file đã đối soát.'):
        hd.append([line])
    hd.column_dimensions['A'].width = 110
    return dot, _xuat(wb)


def xuat_du_thi(dot_id):
    """Danh sách dự thi: sinh viên đã nộp lệ phí – dùng để xếp ca, phòng thi."""
    dot = lay_dot(dot_id)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Danh sách dự thi'
    cot = ['STT', 'MSSV', 'Họ và tên', 'Ngày sinh', 'Lớp', 'Khóa', 'SĐT', 'Email', 'Mã đăng ký', 'Ghi chú']
    _bang(ws, cot, (6, 13, 26, 12, 14, 7, 13, 28, 12, 26))
    for i, dk in enumerate(DK.objects.filter(dot=dot, trang_thai=TT.DA_DOI_SOAT).order_by('lop', 'ma_sv'), 1):
        ws.append([i, dk.ma_sv, dk.ho_ten, _ngay(dk.ngay_sinh), dk.lop, dk.khoa, dk.sdt, dk.email, dk.ma_dang_ky,
                   dk.ghi_chu])
    for row in ws.iter_rows(min_row=2):
        for c in (row[1], row[6]):
            c.number_format = '@'
    ws.freeze_panes = 'C2'
    return dot, _xuat(wb)


DANH_DAU = {'x', 'co', 'c', '1', 'da', 'da nop', 'da doi soat', 'ok', 'yes', 'y', 'true', 'v', '✓', '✔'}


def xem_truoc_doi_soat(dot_id, f):
    """Đọc file đã đánh dấu. Dòng có dấu ở cột "Đã đối soát" được khớp theo Mã đăng ký, thiếu thì theo MSSV (trong đợt)."""
    dot = lay_dot(dot_id)
    if not (f.name or '').lower().endswith('.xlsx'):
        raise DangKyThiError('Chỉ nhận file .xlsx tải từ phần mềm.')
    if f.size > MAX_FILE_MB * 1024 * 1024:
        raise DangKyThiError(f'File vượt quá {MAX_FILE_MB} MB.')
    try:
        wb = load_workbook(f, read_only=True, data_only=True)
    except Exception:
        raise DangKyThiError('Không đọc được file. Hãy dùng file .xlsx đã tải từ phần mềm.')
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    header = col_ma = col_sv = col_dau = None
    for i, r in enumerate(rows[:20]):
        keys = [_khong_dau(x) for x in r]
        if 'da doi soat' in keys and ('ma dang ky' in keys or 'mssv' in keys):
            header, col_dau = i, keys.index('da doi soat')
            col_ma = keys.index('ma dang ky') if 'ma dang ky' in keys else None
            col_sv = keys.index('mssv') if 'mssv' in keys else None
            break
    if header is None:
        raise DangKyThiError('File thiếu cột "Mã đăng ký" / "MSSV" và "Đã đối soát". Hãy dùng file tải từ phần mềm.')
    items, ids, bo_trong = [], [], 0
    dem = {'se_doi_soat': 0, 'da_doi_soat': 0, 'khong_hop_le': 0, 'khong_tim_thay': 0}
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
        m = re.fullmatch(r'DT0*(\d+)', ma)
        if m:
            dk = DK.objects.filter(pk=int(m.group(1)), dot=dot).first()
            if dk and sv and dk.ma_sv != sv:
                dk = None
        if dk is None and sv:
            dk = DK.objects.filter(dot=dot, ma_sv=sv, trang_thai__in=DK.CON_HIEU_LUC).first()
        if dk is None:
            kq = 'khong_tim_thay'
        elif dk.trang_thai == TT.DA_DANG_KY:
            kq = 'se_doi_soat'
            ids.append(dk.id)
        elif dk.trang_thai == TT.DA_DOI_SOAT:
            kq = 'da_doi_soat'
        else:
            kq = 'khong_hop_le'
        dem[kq] += 1
        items.append({'dong': n, 'ma_dang_ky': dk.ma_dang_ky if dk else ma, 'ma_sv': dk.ma_sv if dk else sv,
                      'ho_ten': dk.ho_ten if dk else '', 'trang_thai': dk.get_trang_thai_display() if dk else '',
                      'ket_qua': kq, 'id': dk.id if dk else None})
    return {'dot': dot_dict(dot), 'items': items, 'dem': dem, 'ids': list(dict.fromkeys(ids)), 'bo_trong': bo_trong}


def xuat_hoan_tien(trang_thai=TT.CHO_HOAN_TIEN):
    """Danh sách đề nghị hoàn lệ phí gửi Phòng Tài chính – Kế toán (hoàn về tài khoản đã chuyển)."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Đề nghị hoàn lệ phí'
    cot = ['STT', 'Mã đăng ký', 'MSSV', 'Họ và tên', 'Lớp', 'Đợt thi', 'Số tiền đã nộp', 'Mã giao dịch', 'Ngày xác nhận nộp',
           'Ngày đề nghị hoàn', 'Số tiền hoàn', 'Lý do', 'Trạng thái']
    _bang(ws, cot, (6, 12, 13, 26, 14, 34, 14, 22, 17, 17, 14, 30, 16))
    qs = DK.objects.filter(trang_thai=trang_thai).select_related('dot').order_by('dot_id', 'ngay_yeu_cau_hoan', 'id')
    for i, dk in enumerate(qs, 1):
        ws.append([i, dk.ma_dang_ky, dk.ma_sv, dk.ho_ten, dk.lop, dk.dot.ten_dot, dk.so_tien_da_nop or dk.dot.le_phi,
                   dk.ma_giao_dich, _gio(dk.ngay_doi_soat), _gio(dk.ngay_yeu_cau_hoan),
                   dk.so_tien_hoan or dk.so_tien_da_nop or dk.dot.le_phi, dk.ly_do, dk.get_trang_thai_display()])
    for row in ws.iter_rows(min_row=2):
        row[2].number_format = '@'
        row[6].number_format = row[10].number_format = '#,##0'
    ws.freeze_panes = 'D2'
    hd = wb.create_sheet('Ghi chú')
    for line in (f'Danh sách {TEN_TT[trang_thai].lower()} – xuất lúc {timezone.localtime():%H:%M %d/%m/%Y}',
                 'Hoàn về tài khoản sinh viên đã chuyển (tra theo mã giao dịch trên sao kê). Phần mềm không lưu số tài '
                 'khoản của sinh viên.',
                 'Hoàn xong: cán bộ Trung tâm chọn các dòng trên phần mềm > "Đã hoàn lệ phí".'):
        hd.append([line])
    hd.column_dimensions['A'].width = 110
    return _xuat(wb)
