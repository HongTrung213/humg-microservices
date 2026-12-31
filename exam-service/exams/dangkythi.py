# -*- coding: utf-8 -*-
"""Nghiệp vụ đăng ký dự thi chuẩn đầu ra (CĐR CNTT, CĐR Ngoại ngữ) – thay form Google Forms.

Luồng:
  1. Cán bộ mở đăng ký cho từng đợt thi CĐR: hạn đăng ký, lệ phí, hướng dẫn nộp lệ phí (tài khoản Nhà trường).
  2. Sinh viên CHƯA ĐẠT môn đó đăng ký trên Cổng (Gateway kiểm tra kết quả CĐR trước khi gọi) -> "Chờ nộp lệ phí",
     có mã đăng ký DTxxxxx để ghi trong nội dung chuyển khoản. Tự hủy được khi chưa đối soát và chưa hết hạn.
  3. Như form đăng ký: sinh viên chọn thi đủ các phần (MS01 ngoại ngữ, MS02 CNTT) hoặc bảo lưu một phần (MS03, MS04,
     kèm đợt và phần được bảo lưu). Lệ phí theo hình thức (vd 250.000 / 150.000 đồng). Sinh viên quét mã VietQR (tài
     khoản Nhà trường, đúng số tiền, nội dung theo cú pháp đã thông báo, mặc định "MSSV.Hoten.SĐT.MS0x").
  4. Đối chiếu: cán bộ tải file sao kê -> phần mềm tìm MSSV (hoặc mã DTxxxxx) và mã MS0x trong nội dung, so số tiền
     phải nộp của đăng ký -> xem trước -> xác nhận.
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

from . import cau_hoi as ch_
from . import doi_chieu_bao_luu as dc_
from .models import CauHinhLePhi, DangKyThi as DK, DotThi, GiaoDichLePhi

TT = DK.TrangThai
LOAI_DK = ('CDR_TH', 'CDR_NN')
TEN_MON = {'CDR_TH': 'CĐR Công nghệ thông tin', 'CDR_NN': 'CĐR Ngoại ngữ'}
TEN_TT = dict(TT.choices)
HUONG_DAN_MAC_DINH = ('Quét mã QR để chuyển đúng tài khoản của Nhà trường, đúng số tiền và nội dung. Nếu chuyển khoản '
                      'thủ công, ghi nội dung đúng như trên (MSSV.Họ tên không dấu.SĐT.Mã lệ phí) để phần mềm tự đối '
                      'chiếu.')
HF = DK.HinhThuc
# Mã lệ phí theo form đăng ký: môn (Câu 4) x thi đủ / bảo lưu một phần (Câu 5–7)
MA_LE_PHI = {('CDR_NN', HF.TOAN_PHAN): 'MS01', ('CDR_TH', HF.TOAN_PHAN): 'MS02',
             ('CDR_NN', HF.BAO_LUU): 'MS03', ('CDR_TH', HF.BAO_LUU): 'MS04'}
MON_THEO_MA = {'1': 'CDR_NN', '2': 'CDR_TH', '3': 'CDR_NN', '4': 'CDR_TH'}
# Phần được bảo lưu (Câu 6 CNTT, Câu 7 ngoại ngữ): (mã, phần bảo lưu, phần phải thi)
PHAN_BAO_LUU = {
    'CDR_NN': (('NDV', 'Phần 1: Nghe + Đọc + Viết', 'Phần 2: Nói'),
               ('NOI', 'Phần 2: Nói', 'Phần 1: Nghe + Đọc + Viết')),
    'CDR_TH': (('TN', 'Phần 1: Trắc nghiệm', 'Phần 2: Thực hành'), ('TH', 'Phần 2: Thực hành', 'Phần 1: Trắc nghiệm')),
}
MAU_MAC_DINH = '{MSSV}.{HOTEN}.{SDT}.{MA}'
TU_MAU = {'MSSV': 'MSSV', 'HOTEN': 'họ tên không dấu', 'SDT': 'số điện thoại', 'MA': 'mã lệ phí MS01–MS04',
          'MADK': 'mã đăng ký DTxxxxx'}
_PHAN_CACH = r'[ .\-_]*'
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


def _ascii(v):
    """Bỏ dấu, chỉ giữ chữ, số và dấu cách – app ngân hàng không nhận ký tự đặc biệt trong nội dung chuyển khoản."""
    s = unicodedata.normalize('NFD', str(v or '').replace('Đ', 'D').replace('đ', 'd'))
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return ' '.join(re.sub(r'[^0-9A-Za-z ]', ' ', s).split())


def dien_mau(mau, ma_sv, ho_ten, sdt, ma, ma_dk=''):
    """Điền cú pháp nội dung chuyển khoản. Giá trị trống (vd chưa có SĐT) thì bỏ luôn dấu phân cách đi kèm."""
    gia_tri = {'MSSV': ma_sv, 'HOTEN': _ascii(ho_ten), 'SDT': re.sub(r'\D', '', sdt or ''), 'MA': ma, 'MADK': ma_dk}
    out, cho = '', ''
    for phan in re.split(r'(\{[A-Z]+\})', mau or MAU_MAC_DINH):
        m = re.fullmatch(r'\{([A-Z]+)\}', phan)
        if not m:
            if cho and re.fullmatch(_PHAN_CACH, cho) and re.fullmatch(_PHAN_CACH, phan):
                continue                                  # vừa bỏ một giá trị trống: giữ một dấu phân cách
            if cho and re.fullmatch(_PHAN_CACH, cho):     # "{SDT}.CNTTplus01" khi SĐT trống: không thành ".."
                phan = re.sub(r'^[ .\-_]+', '', phan)
            cho += phan
            continue
        v = gia_tri.get(m.group(1), '')
        if not v:
            continue
        if out or not re.fullmatch(_PHAN_CACH, cho):
            out += cho
        out, cho = out + v, ''
    if not re.fullmatch(_PHAN_CACH, cho):
        out += cho
    return ' '.join(out.split())


def kiem_mau(mau):
    mau = ' '.join(str(mau or '').split())
    if not mau:
        return MAU_MAC_DINH
    if len(mau) > 100:
        raise DangKyThiError('Cú pháp nội dung chuyển khoản quá dài.')
    sai = [t for t in re.findall(r'\{([^}]*)\}', mau) if t not in TU_MAU]
    if sai:
        raise DangKyThiError('Cú pháp chỉ dùng được: ' + ', '.join('{' + k + '}' for k in TU_MAU) + '.')
    if '{MSSV}' not in mau:
        raise DangKyThiError('Cú pháp phải có {MSSV} để phần mềm đối chiếu được sao kê.')
    if re.search(r'[^0-9A-Za-z .\-_]', re.sub(r'\{[A-Z]+\}', '', mau)):
        raise DangKyThiError('Ngoài các mục {…}, cú pháp chỉ dùng chữ không dấu, số, dấu chấm, gạch ngang, '
                             'dấu cách.')
    return mau


def ma_le_phi(dk):
    return MA_LE_PHI.get((dk.dot.loai, dk.hinh_thuc), '')


def phai_nop(dk):
    """Số tiền đăng ký này phải nộp, theo hình thức dự thi."""
    return dk.dot.le_phi_bao_luu if dk.hinh_thuc == HF.BAO_LUU else dk.dot.le_phi


def _phan(loai, ma):
    return next((p for p in PHAN_BAO_LUU.get(loai, ()) if p[0] == ma), None)


def phan_du_thi(dk):
    if dk.hinh_thuc != HF.BAO_LUU:
        return 'Tất cả các phần'
    p = _phan(dk.dot.loai, dk.phan_bao_luu)
    return p[2] if p else ''


def _mau():
    return CauHinhLePhi.lay().mau_noi_dung or MAU_MAC_DINH


def noi_dung_ck(dk, mau=None):
    return dien_mau(mau or _mau(), dk.ma_sv, dk.ho_ten, dk.sdt, ma_le_phi(dk), dk.ma_dang_ky)


def tai_khoan_dict(ch=None):
    ch = ch or CauHinhLePhi.lay()
    return {'ngan_hang_bin': ch.ngan_hang_bin, 'ngan_hang': NGAN_HANG.get(ch.ngan_hang_bin, ch.ngan_hang_bin),
            'so_tai_khoan': ch.so_tai_khoan, 'ten_tai_khoan': ch.ten_tai_khoan,
            'du': bool(ch.ngan_hang_bin and ch.so_tai_khoan), 'nguoi_cap_nhat': ch.nguoi_cap_nhat,
            'mau_noi_dung': ch.mau_noi_dung or MAU_MAC_DINH, 'mau_mac_dinh': MAU_MAC_DINH,
            'mau_vi_du': dien_mau(ch.mau_noi_dung, '2121060001', 'Nguyễn Văn A', '0342453637', 'MS01', 'DT00001'),
            'tu_mau': [{'ma': '{' + k + '}', 'ten': v} for k, v in TU_MAU.items()],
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
    if 'mau_noi_dung' in data:
        ch.mau_noi_dung = kiem_mau(data.get('mau_noi_dung'))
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


def _lui_24_thang(d):
    try:
        return d.replace(year=d.year - 2)
    except ValueError:                                     # 29/02
        return d.replace(year=d.year - 2, day=28)


def cac_dot_bao_luu(dot):
    """Đợt được chọn ở Câu 5 của form: danh sách cán bộ nhập cho đợt, không có thì lấy các đợt cùng môn (không tính
    thi thử) bắt đầu trong 24 tháng trước đợt này – kết quả phần bảo lưu còn hạn 24 tháng tính từ ngày thi."""
    dong = [' '.join(x.split())[:100] for x in (dot.cac_dot_bao_luu or '').splitlines() if x.strip()]
    if dong or not dot.ngay_bat_dau:
        return list(dict.fromkeys(dong))
    qs = DotThi.objects.filter(loai=dot.loai, thi_thu=False, ngay_bat_dau__lt=dot.ngay_bat_dau,
                               ngay_bat_dau__gte=_lui_24_thang(dot.ngay_bat_dau)).order_by('-ngay_bat_dau', '-id')
    return list(dict.fromkeys(d.ten_dot[:100] for d in qs[:24]))


def dot_dict(dot, dem=None, bao_luu=False):
    d = {'id': dot.id, 'ma_dot': dot.ma_dot, 'ten_dot': dot.ten_dot, 'loai': dot.loai,
         'mon': TEN_MON.get(dot.loai, dot.get_loai_display()), 'cdr': 'th' if dot.loai == 'CDR_TH' else 'nn',
         'thi_thu': dot.thi_thu, 'ngay_bat_dau': _ngay(dot.ngay_bat_dau), 'ngay_ket_thuc': _ngay(dot.ngay_ket_thuc),
         'mo_dang_ky': dot.mo_dang_ky, 'dang_mo': dang_mo(dot),
         'han_dang_ky': timezone.localtime(dot.han_dang_ky).strftime('%Y-%m-%dT%H:%M') if dot.han_dang_ky else '',
         'han_dang_ky_text': _gio(dot.han_dang_ky), 'le_phi': dot.le_phi, 'le_phi_text': _tien(dot.le_phi),
         'le_phi_bao_luu': dot.le_phi_bao_luu, 'le_phi_bao_luu_text': _tien(dot.le_phi_bao_luu),
         'nhan_bao_luu': bool(dot.le_phi_bao_luu), 'cac_dot_bao_luu_text': dot.cac_dot_bao_luu,
         'ma_toan_phan': MA_LE_PHI.get((dot.loai, HF.TOAN_PHAN), ''),
         'ma_bao_luu': MA_LE_PHI.get((dot.loai, HF.BAO_LUU), ''),
         'phan_bao_luu': [{'ma': m, 'ten': t, 'thi': th} for m, t, th in PHAN_BAO_LUU.get(dot.loai, ())],
         'huong_dan_nop_tien': dot.huong_dan_nop_tien or HUONG_DAN_MAC_DINH,
         'han_hoan_tien': timezone.localtime(dot.han_hoan_tien).strftime('%Y-%m-%dT%H:%M') if dot.han_hoan_tien else '',
         'han_hoan_text': _gio(han_hoan(dot)), 'cau_hoi': dot.cau_hoi or [],
         'nguong_bao_luu_1': dot.nguong_bao_luu_1, 'nguong_bao_luu_2': dot.nguong_bao_luu_2}
    if bao_luu:
        d['cac_dot_bao_luu'] = cac_dot_bao_luu(dot)
    if dem is not None:
        d['dem'] = dem
    return d


def _dem(dot):
    d = {r['trang_thai']: r['n'] for r in DK.objects.filter(dot=dot).values('trang_thai').annotate(n=Count('id'))}
    d['ALL'] = sum(d.values())
    return d


_TU_TINH = object()


def dang_ky_dict(dk, kem_dot=False, mau=None, doi_chieu=_TU_TINH):
    d = {'id': dk.id, 'ma_dang_ky': dk.ma_dang_ky, 'dot_id': dk.dot_id, 'sinh_vien_id': dk.sinh_vien_id,
         'ma_sv': dk.ma_sv, 'ho_ten': dk.ho_ten, 'ngay_sinh': dk.ngay_sinh.isoformat() if dk.ngay_sinh else None,
         'ngay_sinh_text': _ngay(dk.ngay_sinh), 'lop': dk.lop, 'khoa': dk.khoa, 'sdt': dk.sdt, 'email': dk.email,
         'ghi_chu': dk.ghi_chu, 'trang_thai': dk.trang_thai, 'trang_thai_label': dk.get_trang_thai_display(),
         'ly_do': dk.ly_do, 'nguoi_tao': dk.nguoi_tao, 'nguoi_doi_soat': dk.nguoi_doi_soat,
         'ngay_doi_soat_text': _gio(dk.ngay_doi_soat), 'ngay_dang_ky_text': _gio(dk.ngay_dang_ky),
         'so_tien_da_nop': dk.so_tien_da_nop, 'so_tien_da_nop_text': _tien(dk.so_tien_da_nop),
         'ma_giao_dich': dk.ma_giao_dich, 'so_tien_hoan_text': _tien(dk.so_tien_hoan),
         'ngay_yeu_cau_hoan_text': _gio(dk.ngay_yeu_cau_hoan), 'ngay_hoan_text': _gio(dk.ngay_hoan),
         'nguoi_hoan': dk.nguoi_hoan, 'noi_dung_ck': noi_dung_ck(dk, mau),
         'hinh_thuc': dk.hinh_thuc, 'hinh_thuc_label': dk.get_hinh_thuc_display(),
         'bao_luu': dk.hinh_thuc == HF.BAO_LUU,
         'dot_bao_luu': dk.dot_bao_luu, 'phan_bao_luu': dk.phan_bao_luu,
         'phan_bao_luu_label': (_phan(dk.dot.loai, dk.phan_bao_luu) or ('', ''))[1], 'phan_du_thi': phan_du_thi(dk),
         'ma_le_phi': ma_le_phi(dk), 'so_tien_phai_nop': phai_nop(dk), 'so_tien_phai_nop_text': _tien(phai_nop(dk)),
         'tra_loi': [{'nhan': t.get('nhan', ''), 'gia_tri': ch_.chu(t)} for t in dk.tra_loi or []]}
    if dk.hinh_thuc == HF.BAO_LUU and doi_chieu is not None:     # đối chiếu điểm phần bảo lưu (chỉ cán bộ xem)
        d['doi_chieu'] = dc_.doi_chieu_nhieu([dk]).get(dk.id) if doi_chieu is _TU_TINH else doi_chieu
    if kem_dot:
        now = timezone.now()
        d['dot'] = dot_dict(dk.dot)
        d['huy_duoc'] = dk.trang_thai == TT.DA_DANG_KY and (dk.dot.han_dang_ky is None or now <= dk.dot.han_dang_ky)
        d['hoan_duoc'] = dk.trang_thai == TT.DA_DOI_SOAT and (han_hoan(dk.dot) is None or now <= han_hoan(dk.dot))
    return d


def qr_cho(dk, tk=None):
    """Mã VietQR cho đăng ký đang chờ nộp lệ phí: số tiền theo hình thức dự thi, nội dung theo cú pháp đã thông báo
    ('' nếu chưa nhập tài khoản hoặc lệ phí)."""
    tk = tk or CauHinhLePhi.lay()
    tien = phai_nop(dk)
    if dk.trang_thai != TT.DA_DANG_KY or not (tk.ngan_hang_bin and tk.so_tai_khoan and tien):
        return ''
    return vietqr(tk.ngan_hang_bin, tk.so_tai_khoan, tien, noi_dung_ck(dk, tk.mau_noi_dung))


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
    if 'le_phi_bao_luu' in data:
        so = re.sub(r'\D', '', str(data.get('le_phi_bao_luu') or ''))
        dot.le_phi_bao_luu = int(so) if so else None
        if dot.le_phi_bao_luu is not None and dot.le_phi_bao_luu > 100_000_000:
            raise DangKyThiError('Lệ phí thi bảo lưu không hợp lệ.')
    if dot.le_phi_bao_luu and dot.le_phi and dot.le_phi_bao_luu > dot.le_phi:
        raise DangKyThiError('Lệ phí thi bảo lưu một phần không được cao hơn lệ phí thi đủ các phần.')
    if 'cac_dot_bao_luu' in data:
        dong = [' '.join(x.split())[:100] for x in str(data.get('cac_dot_bao_luu') or '').splitlines() if x.strip()]
        dot.cac_dot_bao_luu = '\n'.join(dict.fromkeys(dong[:30]))
    if 'huong_dan_nop_tien' in data:
        dot.huong_dan_nop_tien = str(data.get('huong_dan_nop_tien') or '').strip()[:4000]
    if 'cau_hoi' in data:
        dot.cau_hoi = chuan_hoa_cau_hoi(data.get('cau_hoi'))
    for k in ('nguong_bao_luu_1', 'nguong_bao_luu_2'):
        if k in data:
            v = str(data.get(k) or '').strip().replace(',', '.')
            try:
                so = float(v) if v else None
            except ValueError:
                raise DangKyThiError('Điểm tối thiểu của phần bảo lưu phải là số.')
            if so is not None and not 0 <= so <= 1000:
                raise DangKyThiError('Điểm tối thiểu của phần bảo lưu không hợp lệ.')
            setattr(dot, k, so)
    dot.save(update_fields=['mo_dang_ky', 'han_dang_ky', 'han_hoan_tien', 'le_phi', 'le_phi_bao_luu', 'cac_dot_bao_luu',
                            'huong_dan_nop_tien', 'cau_hoi', 'nguong_bao_luu_1', 'nguong_bao_luu_2'])
    return dot


def cac_dot():
    """Đợt CĐR cho trang cán bộ (mới nhất trước) kèm số đăng ký theo trạng thái."""
    dots = list(DotThi.objects.filter(loai__in=LOAI_DK).order_by('-ngay_bat_dau', '-id')[:60])
    dem = {}
    for r in DK.objects.filter(dot__in=dots).values('dot_id', 'trang_thai').annotate(n=Count('id')):
        dem.setdefault(r['dot_id'], {})[r['trang_thai']] = r['n']
    return [dot_dict(d, dem.get(d.id, {})) for d in dots]


# ------------------------------------------------------------------ tạo, hủy đăng ký
def _hinh_thuc(dot, data, chi_trong_ds=True):
    """Câu 5–7 của form: thi đủ hay bảo lưu một phần (đợt nào, phần nào). Trả (hinh_thuc, dot_bao_luu, phan_bao_luu)."""
    ht = str(data.get('hinh_thuc') or HF.TOAN_PHAN).strip().upper()
    if ht not in HF.values:
        raise DangKyThiError('Hình thức dự thi không hợp lệ.')
    if ht == HF.TOAN_PHAN:
        return ht, '', ''
    if not dot.le_phi_bao_luu:
        raise DangKyThiError(f'Đợt "{dot.ten_dot}" không nhận đăng ký thi bảo lưu một phần.')
    phan = str(data.get('phan_bao_luu') or '').strip().upper()
    if not _phan(dot.loai, phan):
        raise DangKyThiError('Chọn phần được bảo lưu.')
    dot_bl = _chuoi(data.get('dot_bao_luu'), 100)
    if not dot_bl:
        raise DangKyThiError('Chọn đợt có kết quả phần được bảo lưu.')
    ds = cac_dot_bao_luu(dot) if chi_trong_ds else []
    if ds and dot_bl not in ds:
        raise DangKyThiError('Đợt bảo lưu không có trong danh sách của đợt thi này (kết quả chỉ được bảo lưu '
                             'trong 24 tháng).')
    return ht, dot_bl, phan


def chuan_hoa_cau_hoi(raw):
    """Câu hỏi bổ sung gửi lên dạng danh sách hoặc chuỗi JSON (từ form cấu hình)."""
    import json
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or '[]')
        except ValueError:
            raise DangKyThiError('Danh sách câu hỏi không hợp lệ.')
    try:
        return ch_.chuan_hoa(raw)
    except ch_.CauHoiError as e:
        raise DangKyThiError(str(e))


def _tra_loi(dot, data, bat_buoc):
    try:
        return ch_.kiem_tra(dot.cau_hoi, data.get('tra_loi'), bat_buoc=bat_buoc)
    except ch_.CauHoiError as e:
        raise DangKyThiError(str(e))


def _tao(dot, ma_sv, data, nguoi_tao='', chi_trong_ds=True):
    ma_sv = ''.join(str(ma_sv or '').split())
    if not ma_sv.isdigit() or len(ma_sv) > 20:
        raise DangKyThiError('MSSV không hợp lệ.')
    ho_ten = _chuoi(data.get('ho_ten'), 150)
    if not ho_ten:
        raise DangKyThiError('Thiếu họ tên sinh viên.')
    ht, dot_bl, phan_bl = _hinh_thuc(dot, data, chi_trong_ds)
    tra_loi = _tra_loi(dot, data, bat_buoc=not nguoi_tao)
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
                hinh_thuc=ht, dot_bao_luu=dot_bl, phan_bao_luu=phan_bl, tra_loi=tra_loi,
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
    return _tao(lay_dot(dot_id), data.get('ma_sv'), data, nguoi_tao=nguoi or 'cán bộ', chi_trong_ds=False)


def doi_hinh_thuc(dk_id, data, nguoi):
    """Cán bộ sửa hình thức dự thi khi sinh viên chọn nhầm (chỉ khi chưa nộp lệ phí) – số tiền và mã QR đổi theo."""
    dk = DK.objects.select_related('dot').filter(pk=dk_id).first()
    if not dk:
        raise DangKyThiError('Không tìm thấy đăng ký.')
    if dk.trang_thai != TT.DA_DANG_KY:
        raise DangKyThiError(f'{dk.ma_dang_ky} đã "{dk.get_trang_thai_display()}" – chỉ sửa được khi chưa nộp lệ phí.')
    dk.hinh_thuc, dk.dot_bao_luu, dk.phan_bao_luu = _hinh_thuc(dk.dot, data, chi_trong_ds=False)
    ghi = f'{_chuoi(nguoi, 60) or "Cán bộ"} sửa hình thức: {dk.get_hinh_thuc_display()} ({ma_le_phi(dk)})'
    dk.ly_do = _chuoi(ghi, 255)
    dk.save(update_fields=['hinh_thuc', 'dot_bao_luu', 'phan_bao_luu', 'ly_do', 'ngay_cap_nhat'])
    return dk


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


def sv_tong_quan(ma_sv, sinh_vien_id=None):
    mo = [d for d in DotThi.objects.filter(loai__in=LOAI_DK, mo_dang_ky=True).order_by('ngay_bat_dau', 'id')
          if dang_mo(d)]
    regs = list(DK.objects.filter(ma_sv=ma_sv).select_related('dot').order_by('-ngay_dang_ky', '-id')[:30])
    tk = CauHinhLePhi.lay()
    ds = []
    for x in regs:
        d = dang_ky_dict(x, kem_dot=True, mau=tk.mau_noi_dung, doi_chieu=None)
        d['qr'] = qr_cho(x, tk)
        ds.append(d)
    if not sinh_vien_id:
        sinh_vien_id = next((x.sinh_vien_id for x in regs if x.sinh_vien_id), None)
    dot_mo = []
    for d in mo:
        x = dot_dict(d, bao_luu=True)
        if d.le_phi_bao_luu:            # gợi ý trên form: kết quả của chính sinh viên trong 24 tháng (cùng môn)
            x['ket_qua_cu'] = dc_.ket_qua_cu(sinh_vien_id, d, PHAN_BAO_LUU.get(d.loai, ()))
        dot_mo.append(x)
    return {'dot_mo': dot_mo, 'dang_ky': ds, 'tai_khoan': tai_khoan_dict(tk)}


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
    ht = params.get('hinh_thuc') or ''
    if ht == HF.TOAN_PHAN:
        qs = qs.filter(hinh_thuc=HF.TOAN_PHAN)
    elif ht in (HF.BAO_LUU, 'CAN_KIEM_TRA'):
        qs = qs.filter(hinh_thuc=HF.BAO_LUU)
        if ht == 'CAN_KIEM_TRA':                 # bảo lưu chưa khớp điểm đợt cũ (đối chiếu trong phần mềm)
            dc = dc_.doi_chieu_nhieu(list(qs.select_related('dot')))
            qs = qs.filter(id__in=[i for i, x in dc.items() if x['can_kiem_tra']])
    return qs


def tong_bao_luu(dot):
    """Số đăng ký bảo lưu còn hiệu lực của đợt và số cần cán bộ kiểm tra (đối chiếu điểm chưa hợp lệ)."""
    ds = list(DK.objects.filter(dot=dot, hinh_thuc=HF.BAO_LUU).exclude(trang_thai=TT.HUY).select_related('dot'))
    dc = dc_.doi_chieu_nhieu(ds)
    return {'tong': len(ds), 'can_kiem_tra': sum(1 for x in dc.values() if x['can_kiem_tra'])}


def danh_sach(dot_id, params):
    dot = lay_dot(dot_id)
    qs = loc(dot, params)
    mau = _mau()
    rows = list(qs.select_related('dot').order_by('trang_thai', 'lop', 'ma_sv')[:5000])
    dc = dc_.doi_chieu_nhieu(rows)
    return {'dot': dot_dict(dot, _dem(dot), bao_luu=True), 'tong': qs.count(), 'bao_luu': tong_bao_luu(dot),
            'rows': [dang_ky_dict(x, mau=mau, doi_chieu=dc.get(x.id)) for x in rows]}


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
            dk.so_tien_da_nop = dk.so_tien_da_nop or phai_nop(dk)
        elif trang_thai == TT.DA_DOI_SOAT:                       # rút yêu cầu hoàn
            dk.ngay_yeu_cau_hoan = None
        elif trang_thai == TT.DA_DANG_KY:                        # xác nhận nhầm / mở lại
            dk.ngay_doi_soat, dk.nguoi_doi_soat, dk.so_tien_da_nop, dk.ma_giao_dich = None, '', None, ''
        elif trang_thai == TT.CHO_HOAN_TIEN:
            dk.ngay_yeu_cau_hoan = now
        elif trang_thai == TT.DA_HOAN_TIEN:
            dk.ngay_hoan, dk.nguoi_hoan = now, nguoi or dk.nguoi_hoan
            dk.so_tien_hoan = hoan if hoan is not None else (dk.so_tien_da_nop or phai_nop(dk))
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


def _ma_ms(txt):
    """Mã lệ phí MS01–MS04 ghi trong nội dung (đã bỏ dấu, viết hoa)."""
    return {f'MS0{x}' for x in re.findall(r'MS\s?0?([1-4])(?!\d)', txt)}


def _loc_theo_ma(ds, ms, so_tien=None):
    """Nhiều đăng ký đang chờ cùng MSSV (vd vừa thi CNTT vừa thi ngoại ngữ): chọn theo mã MS0x, rồi theo số tiền."""
    if len(ds) > 1 and ms:
        dung = [d for d in ds if ma_le_phi(d) in ms]
        cung_mon = [d for d in ds if d.dot.loai in {MON_THEO_MA[m[-1]] for m in ms}]
        ds = dung or cung_mon or ds
    if len(ds) > 1 and so_tien:
        dung_tien = [d for d in ds if phai_nop(d) == so_tien]
        ds = dung_tien or ds
    return ds


def tim_dang_ky(noi_dung, so_tien=None):
    """Tìm đăng ký theo nội dung chuyển khoản: mã DTxxxxx nếu có (ngân hàng có thể bỏ dấu cách); không có thì theo MSSV
    của đăng ký đang chờ nộp, phân biệt môn bằng mã MS0x và số tiền. Trả DangKyThi hoặc None."""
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
        ds = _loc_theo_ma(ds, _ma_ms(txt), so_tien)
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
    dk = tim_dang_ky(gd['noi_dung'], gd['so_tien'])
    if dk is None:
        return 'KHONG_KHOP', None
    if dk.trang_thai != TT.DA_DANG_KY:
        return 'DA_NOP', dk
    tien = phai_nop(dk)
    if tien and gd['so_tien'] < tien:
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
    cho_nop = set(DK.objects.filter(trang_thai=TT.DA_DANG_KY).values_list('ma_sv', flat=True))
    for gd in gds:
        kq, dk = ('TRUNG', None) if gd['ma_giao_dich'] in da_thay else phan_loai(gd)
        da_thay.add(gd['ma_giao_dich'])
        dem[kq] += 1
        txt = _khong_dau(gd['noi_dung']).upper()
        lien_quan = (dk is not None or re.search(r'DT\s?\d{5}', txt)
                     or bool(cho_nop & set(re.sub(r'\D', ' ', txt).split())))   # có MSSV đang chờ -> cán bộ xem
        if kq in ('KHOP', 'THIEU_TIEN', 'DA_NOP') or (kq == 'KHONG_KHOP' and lien_quan):
            items.append({'ma_giao_dich': gd['ma_giao_dich'], 'so_tien_text': _tien(gd['so_tien']),
                          'noi_dung': gd['noi_dung'][:120], 'thoi_gian': gd['thoi_gian'], 'ket_qua': kq,
                          'ma_dang_ky': dk.ma_dang_ky if dk else '', 'ho_ten': dk.ho_ten if dk else '',
                          'ma_sv': dk.ma_sv if dk else '', 'dot': dk.dot.ten_dot if dk else '',
                          'le_phi_text': _tien(phai_nop(dk)) if dk else '', 'ma_le_phi': ma_le_phi(dk) if dk else ''})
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


def _them_cot(ws, sau, ten_cot):
    """Thêm cột câu hỏi bổ sung của đợt vào cuối bảng (đã có dòng tiêu đề)."""
    bold, fill = Font(bold=True), PatternFill('solid', fgColor='FCE4D6')
    for j, ten in enumerate(ten_cot, sau + 1):
        c = ws.cell(row=1, column=j, value=ten)
        c.font, c.fill, c.alignment = bold, fill, Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = 30


def _xuat(wb):
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


COT_DS = ['STT', 'Mã đăng ký', 'MSSV', 'Họ và tên', 'Ngày sinh', 'Lớp', 'Khóa', 'SĐT', 'Email', 'Ngày đăng ký',
          'Hình thức', 'Mã lệ phí', 'Phải nộp', 'Nội dung chuyển khoản', 'Trạng thái', 'Đã đối soát',
          'Ghi chú của sinh viên', 'Ghi chú của cán bộ', 'Phần bảo lưu', 'Đợt bảo lưu', 'Đối chiếu bảo lưu']


def _cot_bao_luu(dk, dc):
    """Ba cột bảo lưu của file xuất: phần, đợt, kết quả đối chiếu điểm đợt cũ."""
    if dk.hinh_thuc != HF.BAO_LUU:
        return ['', '', '']
    x = dc.get(dk.id) or {}
    return [(_phan(dk.dot.loai, dk.phan_bao_luu) or ('', dk.phan_bao_luu))[1], dk.dot_bao_luu,
            f"{x.get('nhan', '')}: {x.get('chi_tiet', '')}" if x else '']


def xuat_doi_soat(dot_id):
    dot = lay_dot(dot_id)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Danh sách đăng ký'
    _bang(ws, COT_DS, (6, 12, 13, 26, 12, 14, 7, 13, 28, 17, 18, 10, 11, 42, 16, 12, 26, 24))
    qs = DK.objects.filter(dot=dot, trang_thai__in=DK.CON_HIEU_LUC).select_related('dot').order_by(
        'trang_thai', 'lop', 'ma_sv')
    mau = _mau()
    qs = list(qs)
    dc = dc_.doi_chieu_nhieu(qs)
    them_cot, lay = ch_.cot_xuat(dot.cau_hoi, [dk.tra_loi for dk in qs])
    _them_cot(ws, len(COT_DS), them_cot)
    for i, dk in enumerate(qs, 1):
        ht = 'Thi đủ' if dk.hinh_thuc == HF.TOAN_PHAN else f'Bảo lưu – thi {phan_du_thi(dk)}'
        ws.append([i, dk.ma_dang_ky, dk.ma_sv, dk.ho_ten, _ngay(dk.ngay_sinh), dk.lop, dk.khoa, dk.sdt, dk.email,
                   _gio(dk.ngay_dang_ky), ht, ma_le_phi(dk), phai_nop(dk), noi_dung_ck(dk, mau),
                   dk.get_trang_thai_display(), 'x' if dk.trang_thai == TT.DA_DOI_SOAT else '', dk.ghi_chu, dk.ly_do]
                  + _cot_bao_luu(dk, dc) + lay(dk.tra_loi))
    for row in ws.iter_rows(min_row=2):
        for c in (row[2], row[7]):
            c.number_format = '@'
        row[12].number_format = '#,##0'
    ws.freeze_panes = 'D2'
    hd = wb.create_sheet('Hướng dẫn')
    for line in (f'Đăng ký dự thi "{dot.ten_dot}" – xuất lúc {timezone.localtime():%H:%M %d/%m/%Y}',
                 f'Lệ phí thi đủ ({MA_LE_PHI[(dot.loai, HF.TOAN_PHAN)]}): {_tien(dot.le_phi) or "chưa nhập"}; '
                 f'bảo lưu một phần ({MA_LE_PHI[(dot.loai, HF.BAO_LUU)]}): '
                 f'{_tien(dot.le_phi_bao_luu) or "không nhận"}. '
                 f'Cú pháp nội dung chuyển khoản: {mau}.',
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
    cot = ['STT', 'MSSV', 'Họ và tên', 'Ngày sinh', 'Lớp', 'Khóa', 'SĐT', 'Email', 'Mã đăng ký', 'Hình thức',
           'Phần dự thi', 'Đợt bảo lưu', 'Ghi chú', 'Đối chiếu bảo lưu']
    _bang(ws, cot, (6, 13, 26, 12, 14, 7, 13, 28, 12, 14, 26, 28, 26, 40))
    qs = list(DK.objects.filter(dot=dot, trang_thai=TT.DA_DOI_SOAT).select_related('dot').order_by('lop', 'ma_sv'))
    dc = dc_.doi_chieu_nhieu(qs)
    them_cot, lay = ch_.cot_xuat(dot.cau_hoi, [dk.tra_loi for dk in qs])
    _them_cot(ws, len(cot), them_cot)
    for i, dk in enumerate(qs, 1):
        ws.append([i, dk.ma_sv, dk.ho_ten, _ngay(dk.ngay_sinh), dk.lop, dk.khoa, dk.sdt, dk.email, dk.ma_dang_ky,
                   'Thi đủ' if dk.hinh_thuc == HF.TOAN_PHAN else 'Bảo lưu', phan_du_thi(dk), dk.dot_bao_luu,
                   dk.ghi_chu, _cot_bao_luu(dk, dc)[2]] + lay(dk.tra_loi))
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
        ws.append([i, dk.ma_dang_ky, dk.ma_sv, dk.ho_ten, dk.lop, dk.dot.ten_dot, dk.so_tien_da_nop or phai_nop(dk),
                   dk.ma_giao_dich, _gio(dk.ngay_doi_soat), _gio(dk.ngay_yeu_cau_hoan),
                   dk.so_tien_hoan or dk.so_tien_da_nop or phai_nop(dk), dk.ly_do, dk.get_trang_thai_display()])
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
