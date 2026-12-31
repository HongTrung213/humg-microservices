"""Nghiệp vụ đăng ký lớp bồi dưỡng chuẩn đầu ra (CĐR Tin học, CĐR Ngoại ngữ) và lớp TATCPlus (sinh viên chưa đủ
điều kiện học tiếng Anh chính khóa). Học phí cả 3 loại nộp vào tài khoản của Trung tâm.

Luồng đã chốt với Trung tâm (12/2026):
1. Cấu hình theo loại lớp: mở / đóng đăng ký, học phí và hướng dẫn nộp tiền, sĩ số tối thiểu để mở lớp, sĩ số tối đa.
2. Sinh viên đăng ký trên Cổng, chọn hình thức học -> Đã đăng ký.
3. Số sinh viên chờ xếp lớp (chưa có lớp) của một hình thức đạt sĩ số tối thiểu -> cán bộ thấy cảnh báo khi đăng nhập.
4. Sinh viên quét mã VietQR (tài khoản Trung tâm, đúng học phí, nội dung theo cú pháp của từng loại lớp, vd TATCPlus:
   "MSSV HoTen SĐT TATCPlus Khóa"). Cán bộ tải file sao kê -> phần mềm khớp theo mã đăng ký hoặc MSSV + chữ cố định
   của cú pháp / đúng học phí -> xem trước -> xác nhận -> Đã đối soát. Vẫn dùng được cách cũ: tải danh sách, đánh dấu
   cột "Đã đối soát" rồi tải lại; hoặc tích từng sinh viên. Sinh viên hoãn học đợt trước (đã nộp) chọn "bảo lưu từ đợt"
   khi đăng ký: không có mã QR, cán bộ kiểm tra rồi xác nhận Đã đối soát.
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

from . import cau_hoi as ch_
from . import thanh_toan as tt_
from .models import (LOAI_BD, CampaignStudent, Campaign, CauHinhLopBoiDuong, ClassGroup, DangKyBoiDuong, GiaoDichHocPhi,
                     Registration, TaiKhoanHocPhi)
from .modes import LearningMode, phone_for

TT = DangKyBoiDuong.TrangThai
TEN_LOAI = dict(LOAI_BD)
TEN_HINH_THUC = dict(LearningMode.choices)
TEN_MON_MAC_DINH = {'CDR_TH': 'Bồi dưỡng và ôn luyện CĐR CNTT (CNTTplus01)',
                    'CDR_NN': 'Bồi dưỡng và ôn luyện CĐR Ngoại ngữ (cdrTA02)',
                    'TATCPLUS': 'Tiếng Anh tăng cường TATCPlus'}
# Cú pháp nội dung chuyển khoản mặc định, theo 2 form Trung tâm đang dùng (tài khoản Trung tâm 2153088587 BIDV):
# - Lớp ôn luyện CĐR: "masinhvien.hovaten.sodienthoai.cdrTA02" (CĐR NN) / "....CNTTplus01" (CĐR CNTT), họ tên có dấu cách.
# - TATCPlus: "(MSSV) (Họ và tên) (Số điện thoại) (TATCPlus) (KHÓA)", vd "2621010001 NguyenVanA 0907654321 TATCPlus K71".
MAU_MAC_DINH = {'CDR_TH': '{MSSV}.{HOTEN}.{SDT}.CNTTplus01', 'CDR_NN': '{MSSV}.{HOTEN}.{SDT}.cdrTA02',
                'TATCPLUS': '{MSSV} {HOTENLIEN} {SDT} TATCPlus {KHOA}'}
TU_MAU = {'MSSV': 'MSSV', 'HOTENLIEN': 'họ tên không dấu, viết liền (NguyenVanA)',
          'HOTEN': 'họ tên không dấu, có dấu cách', 'SDT': 'số điện thoại', 'KHOA': 'khóa (K71)',
          'MADK': 'mã đăng ký (TA00012)'}
TIEN_TO = DangKyBoiDuong.TIEN_TO
LOAI_THEO_TIEN_TO = {v: k for k, v in TIEN_TO.items()}


class BoiDuongError(Exception):
    pass


# ------------------------------------------------------------------ cấu hình
def cau_hinh(loai):
    if loai not in TEN_LOAI:
        raise BoiDuongError('Loại lớp không hợp lệ.')
    obj, _ = CauHinhLopBoiDuong.objects.get_or_create(loai=loai, defaults={'ten_mon': TEN_MON_MAC_DINH[loai]})
    return obj


def tat_ca_cau_hinh():
    return [cau_hinh(loai) for loai, _ in LOAI_BD]


def cau_hinh_dict(ch):
    return {'loai': ch.loai, 'loai_label': ch.get_loai_display(), 'mo_dang_ky': ch.mo_dang_ky, 'hoc_phi': ch.hoc_phi,
            'hoc_phi_text': f'{ch.hoc_phi:,}'.replace(',', '.') + ' đồng' if ch.hoc_phi else '',
            'huong_dan_nop_tien': ch.huong_dan_nop_tien, 'si_so_toi_thieu': ch.si_so_toi_thieu,
            'si_so_toi_da': ch.si_so_toi_da, 'ten_mon': ch.ten_mon or TEN_MON_MAC_DINH[ch.loai],
            'cho_truc_tiep': ch.cho_truc_tiep, 'cho_truc_tuyen': ch.cho_truc_tuyen,
            'hinh_thuc': [{'value': m, 'label': TEN_HINH_THUC[m]} for m in ch.hinh_thuc],
            'mau_noi_dung': mau(ch), 'mau_mac_dinh': MAU_MAC_DINH[ch.loai],
            'mau_vi_du': tt_.dien_mau(mau(ch), _gia_tri('2621010001', 'Nguyễn Văn A', '0907654321', 'K71',
                                                        f'{TIEN_TO[ch.loai]}00012')),
            'tu_mau': [{'ma': '{' + k + '}', 'ten': v} for k, v in TU_MAU.items()],
            'cac_dot_bao_luu': cac_dot_bao_luu(ch), 'cac_dot_bao_luu_text': ch.cac_dot_bao_luu,
            'cau_hoi': ch.cau_hoi or [],
            'updated_by': ch.updated_by, 'updated_at': ch.updated_at.isoformat() if ch.updated_at else None}


def mau(ch):
    return ch.mau_noi_dung or MAU_MAC_DINH[ch.loai]


def cac_dot_bao_luu(ch):
    return list(dict.fromkeys(' '.join(x.split())[:120] for x in (ch.cac_dot_bao_luu or '').splitlines() if x.strip()))


# ------------------------------------------------------------------ tài khoản Trung tâm, mã QR học phí
def tai_khoan_dict(tk=None):
    tk = tk or TaiKhoanHocPhi.lay()
    return {'ngan_hang_bin': tk.ngan_hang_bin, 'ngan_hang': tt_.NGAN_HANG.get(tk.ngan_hang_bin, tk.ngan_hang_bin),
            'so_tai_khoan': tk.so_tai_khoan, 'ten_tai_khoan': tk.ten_tai_khoan,
            'du': bool(tk.ngan_hang_bin and tk.so_tai_khoan), 'nguoi_cap_nhat': tk.nguoi_cap_nhat,
            'cac_ngan_hang': [{'bin': k, 'ten': v} for k, v in tt_.NGAN_HANG.items()]}


def cap_nhat_tai_khoan(data, nguoi=''):
    tk = TaiKhoanHocPhi.lay()
    bin_nh = re.sub(r'\D', '', str(data.get('ngan_hang_bin') or ''))
    so_tk = re.sub(r'[^0-9A-Za-z]', '', str(data.get('so_tai_khoan') or ''))
    if bin_nh and bin_nh not in tt_.NGAN_HANG:
        raise BoiDuongError('Chọn ngân hàng trong danh sách.')
    if so_tk and not (4 <= len(so_tk) <= 19):
        raise BoiDuongError('Số tài khoản không hợp lệ.')
    tk.ngan_hang_bin, tk.so_tai_khoan = bin_nh, so_tk
    tk.ten_tai_khoan = tt_.chuoi(data.get('ten_tai_khoan'), 120).upper()
    tk.nguoi_cap_nhat = nguoi or tk.nguoi_cap_nhat
    tk.save()
    return tk


def _khoa(v):
    """Khóa ghi trong nội dung chuyển khoản: "71" / "K71" / "Khóa 71" -> "K71"."""
    so = re.findall(r'\d{2,3}', str(v or ''))
    return f'K{so[0]}' if so else tt_.ascii_ten(v).replace(' ', '')[:10]


def _gia_tri(ma_sv, ho_ten, sdt, khoa, ma_dk):
    ten = tt_.ascii_ten(ho_ten)
    return {'MSSV': ma_sv, 'HOTEN': ten, 'HOTENLIEN': ten.replace(' ', ''), 'SDT': re.sub(r'\D', '', sdt or ''),
            'KHOA': _khoa(khoa), 'MADK': ma_dk}


def _cfg(cfg=None):
    return cfg if cfg is not None else {ch.loai: ch for ch in tat_ca_cau_hinh()}


def phai_nop(dk, cfg=None):
    """Học phí đăng ký này phải nộp: 0 nếu sinh viên bảo lưu từ đợt trước (đã nộp)."""
    if dk.bao_luu_tu:
        return 0
    return _cfg(cfg)[dk.loai].hoc_phi


def noi_dung_ck(dk, cfg=None):
    return tt_.dien_mau(mau(_cfg(cfg)[dk.loai]), _gia_tri(dk.ma_sv, dk.ho_ten, dk.sdt, dk.khoa, dk.ma_dang_ky))


def qr_cho(dk, tk=None, cfg=None):
    """Mã VietQR cho đăng ký đang chờ nộp học phí ('' nếu chưa nhập tài khoản / học phí, hoặc không phải nộp)."""
    tk = tk or TaiKhoanHocPhi.lay()
    tien = phai_nop(dk, cfg)
    if dk.trang_thai != TT.DA_DANG_KY or dk.dot_id or not (tk.ngan_hang_bin and tk.so_tai_khoan and tien):
        return ''
    return tt_.vietqr(tk.ngan_hang_bin, tk.so_tai_khoan, tien, noi_dung_ck(dk, cfg))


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
    if 'mau_noi_dung' in data:
        try:
            ch.mau_noi_dung = tt_.kiem_mau(data.get('mau_noi_dung'), TU_MAU, MAU_MAC_DINH[ch.loai])
        except tt_.ThanhToanError as exc:
            raise BoiDuongError(str(exc))
    if 'cac_dot_bao_luu' in data:
        dong = [' '.join(x.split())[:120] for x in str(data.get('cac_dot_bao_luu') or '').splitlines() if x.strip()]
        ch.cac_dot_bao_luu = '\n'.join(dict.fromkeys(dong[:20]))
    if 'cau_hoi' in data:
        ch.cau_hoi = chuan_hoa_cau_hoi(data.get('cau_hoi'))
    ch.updated_by = nguoi
    ch.save()
    return ch


def chuan_hoa_cau_hoi(raw):
    """Câu hỏi bổ sung gửi lên dạng danh sách hoặc chuỗi JSON (từ form cấu hình)."""
    import json
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or '[]')
        except ValueError:
            raise BoiDuongError('Danh sách câu hỏi không hợp lệ.')
    try:
        return ch_.chuan_hoa(raw)
    except ch_.CauHoiError as exc:
        raise BoiDuongError(str(exc))


# ------------------------------------------------------------------ dữ liệu
def dang_ky_dict(dk, cfg=None):
    cfg = _cfg(cfg)
    tien = phai_nop(dk, cfg)
    d = {'id': dk.id, 'ma_dang_ky': dk.ma_dang_ky, 'loai': dk.loai, 'loai_label': dk.get_loai_display(),
         'ma_sv': dk.ma_sv, 'ho_ten': dk.ho_ten, 'lop': dk.lop, 'khoa': dk.khoa, 'sdt': dk.sdt, 'email': dk.email,
         'hinh_thuc': dk.hinh_thuc, 'hinh_thuc_label': TEN_HINH_THUC.get(dk.hinh_thuc, ''), 'ghi_chu': dk.ghi_chu,
         'trang_thai': dk.trang_thai, 'trang_thai_label': dk.get_trang_thai_display(),
         'ngay_dang_ky': dk.ngay_dang_ky.isoformat() if dk.ngay_dang_ky else None,
         'ngay_doi_soat': dk.ngay_doi_soat.isoformat() if dk.ngay_doi_soat else None,
         'nguoi_doi_soat': dk.nguoi_doi_soat, 'ly_do': dk.ly_do, 'dot_id': dk.dot_id,
         'dot_ten': dk.dot.name if dk.dot_id else '', 'dot_status': dk.dot.status if dk.dot_id else '',
         'nhom': None, 'bao_luu_tu': dk.bao_luu_tu, 'phai_nop': tien, 'phai_nop_text': tt_.tien(tien),
         'noi_dung_ck': noi_dung_ck(dk, cfg), 'so_tien_da_nop': dk.so_tien_da_nop,
         'so_tien_da_nop_text': tt_.tien(dk.so_tien_da_nop), 'ma_giao_dich': dk.ma_giao_dich,
         'tra_loi': [{'nhan': t.get('nhan', ''), 'gia_tri': ch_.chu(t)} for t in dk.tra_loi or []]}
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
    bao_luu_tu = ' '.join(str(data.get('bao_luu_tu') or '').split())[:120]
    if bao_luu_tu and not can_bo:
        ds = cac_dot_bao_luu(ch)
        if bao_luu_tu not in ds:
            raise BoiDuongError('Đợt bảo lưu không có trong danh sách Trung tâm đã thông báo.')
    try:
        tra_loi = ch_.kiem_tra(ch.cau_hoi, data.get('tra_loi'), bat_buoc=not can_bo)
    except ch_.CauHoiError as exc:
        raise BoiDuongError(str(exc))
    try:
        dk = DangKyBoiDuong.objects.create(
            loai=loai, ma_sv=ma_sv, ho_ten=ho_ten[:255], lop=(data.get('lop') or '')[:100],
            khoa=(data.get('khoa') or '')[:50], sdt=sdt, email=(data.get('email') or '')[:254],
            hinh_thuc=hinh_thuc, ghi_chu=(data.get('ghi_chu') or '').strip()[:255], bao_luu_tu=bao_luu_tu,
            tra_loi=tra_loi)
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
       'Ngày đăng ký', 'Trạng thái', 'Đã đối soát', 'Ghi chú của sinh viên', 'Ghi chú của cán bộ', 'Phải nộp',
       'Nội dung chuyển khoản', 'Bảo lưu từ đợt']


def xuat_cho_xep(loai):
    ch = cau_hinh(loai)
    cfg = _cfg()
    wb = Workbook()
    ws = wb.active
    ws.title = 'Danh sách chờ xếp lớp'
    ws.append(COT)
    bold, fill = Font(bold=True), PatternFill('solid', fgColor='D9E2F3')
    for c in ws[1]:
        c.font, c.fill, c.alignment = bold, fill, Alignment(horizontal='center', vertical='center', wrap_text=True)
    ds = list(cho_xep(loai).order_by('hinh_thuc', 'ngay_dang_ky', 'id'))
    them_cot, lay = ch_.cot_xuat(ch.cau_hoi, [dk.tra_loi for dk in ds])
    fill_q = PatternFill('solid', fgColor='FCE4D6')
    for j, ten in enumerate(them_cot, len(COT) + 1):
        c = ws.cell(row=1, column=j, value=ten)
        c.font, c.fill, c.alignment = bold, fill_q, Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = 30
    for i, dk in enumerate(ds, 1):
        ws.append([i, dk.ma_dang_ky, dk.ma_sv, dk.ho_ten, dk.lop, dk.khoa, dk.sdt, dk.email,
                   TEN_HINH_THUC.get(dk.hinh_thuc, ''), timezone.localtime(dk.ngay_dang_ky).strftime('%d/%m/%Y %H:%M'),
                   dk.get_trang_thai_display(), 'x' if dk.trang_thai in DangKyBoiDuong.DA_NOP else '',
                   dk.ghi_chu, dk.ly_do, phai_nop(dk, cfg), noi_dung_ck(dk, cfg), dk.bao_luu_tu] + lay(dk.tra_loi))
    for col, w in zip(range(1, len(COT) + 1), (6, 12, 13, 26, 14, 8, 13, 28, 13, 17, 16, 12, 28, 24, 12, 44, 28)):
        ws.column_dimensions[get_column_letter(col)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in (row[2], row[6]):
            c.number_format = '@'
        row[14].number_format = '#,##0'
    ws.freeze_panes = 'C2'
    hd = wb.create_sheet('Hướng dẫn')
    for line in (f'Danh sách chờ xếp lớp bồi dưỡng {ch.get_loai_display()} – xuất lúc '
                 f'{timezone.localtime():%H:%M %d/%m/%Y}',
                 f'1. Đối chiếu từng dòng với sao kê ngân hàng (cột "Nội dung chuyển khoản"; cú pháp: {mau(ch)}). '
                 'Nhanh hơn: tải thẳng file sao kê lên mục "Tải sao kê để đối chiếu".',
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
    tien_to = TIEN_TO.get(loai, 'BD')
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


# ------------------------------------------------------------------ đối soát bằng file sao kê tài khoản Trung tâm
def _cho_nop():
    return DangKyBoiDuong.objects.filter(trang_thai=TT.DA_DANG_KY, dot__isnull=True)


def tim_dang_ky(noi_dung, so_tien=None, cfg=None):
    """Tìm đăng ký theo nội dung chuyển khoản. Trả DangKyBoiDuong hoặc None.
    1. Có mã đăng ký (TH / NN / TA + 5 số). Ngân hàng có thể bỏ dấu cách: khi đó chỉ nhận nếu nội dung có cả MSSV.
    2. Không có mã: MSSV của đăng ký đang chờ nộp, và nội dung có chữ cố định của cú pháp (vd "TATCPlus") hoặc số tiền
       đúng bằng học phí – tài khoản Trung tâm còn nhận nhiều khoản khác nên không khớp chỉ bằng MSSV.
    3. Không có đăng ký chờ nộp: MSSV + chữ cố định của đăng ký đã đối soát / bảo lưu (chuyển lần hai)."""
    cfg = _cfg(cfg)
    txt = tt_.khong_dau(noi_dung).upper()
    gon = re.sub(r'[^A-Z0-9]', '', txt)
    for m in re.finditer(r'(?<![A-Z0-9])(TH|NN|TA)\s?(\d{5})(?!\d)', txt):
        dk = DangKyBoiDuong.objects.filter(pk=int(m.group(2)), loai=LOAI_THEO_TIEN_TO[m.group(1)]).first()
        if dk:
            return dk
    for m in re.finditer(r'(TH|NN|TA)(\d{5})', gon):
        dk = DangKyBoiDuong.objects.filter(pk=int(m.group(2)), loai=LOAI_THEO_TIEN_TO[m.group(1)]).first()
        if dk and dk.ma_sv in gon:
            return dk
    cac_so = {x for x in re.split(r'\D+', txt) if len(x) >= 8}
    if not cac_so:
        return None
    ung = []
    for dk in _cho_nop().filter(ma_sv__in=cac_so):
        co_chu = any(w in gon for w in tt_.tu_co_dinh(mau(cfg[dk.loai])))
        dung_tien = bool(so_tien) and so_tien == phai_nop(dk, cfg)
        if co_chu or dung_tien:
            ung.append((co_chu and dung_tien, co_chu, dk))
    for i in (0, 1):
        tot = [x for x in ung if x[i]]
        if tot:
            ung = tot
            break
    if ung:
        return ung[0][2] if len(ung) == 1 else None
    # 3. Không còn đăng ký chờ nộp: có thể là chuyển lần hai cho đăng ký đã đối soát / bảo lưu -> báo "Đã nộp" để cán bộ hoàn
    da_nop = [dk for dk in DangKyBoiDuong.objects.filter(ma_sv__in=cac_so, trang_thai__in=DangKyBoiDuong.DA_NOP)
              if any(w in gon for w in tt_.tu_co_dinh(mau(cfg[dk.loai])))]
    return da_nop[0] if len(da_nop) == 1 else None


def phan_loai(gd, cfg=None):
    """gd: {ma_giao_dich, so_tien, noi_dung, thoi_gian}. Trả (ket_qua, dang_ky)."""
    if GiaoDichHocPhi.objects.filter(ma_giao_dich=gd['ma_giao_dich']).exists():
        return 'TRUNG', None
    dk = tim_dang_ky(gd['noi_dung'], gd['so_tien'], cfg)
    if dk is None:
        return 'KHONG_KHOP', None
    if dk.trang_thai != TT.DA_DANG_KY or dk.dot_id:
        return 'DA_NOP', dk
    tien = phai_nop(dk, cfg)
    if tien and gd['so_tien'] < tien:
        return 'THIEU_TIEN', dk
    return 'KHOP', dk


@transaction.atomic
def ghi_nhan(gd, nguoi='', cfg=None):
    """Áp dụng một giao dịch: KHOP -> Đã đối soát. Lưu giao dịch có liên quan (không lưu giao dịch không khớp)."""
    kq, dk = phan_loai(gd, cfg)
    if kq in ('TRUNG', 'KHONG_KHOP'):
        return kq, dk
    if kq == 'KHOP':
        dk = DangKyBoiDuong.objects.select_for_update().get(pk=dk.pk)
        if dk.trang_thai != TT.DA_DANG_KY or dk.dot_id:
            kq = 'DA_NOP'
        else:
            dk.trang_thai, dk.so_tien_da_nop, dk.ma_giao_dich = TT.DA_DOI_SOAT, gd['so_tien'], gd['ma_giao_dich']
            dk.ngay_doi_soat = timezone.now()
            dk.nguoi_doi_soat = f'{nguoi} (sao kê)' if nguoi else 'Sao kê'
            dk.save()
    GiaoDichHocPhi.objects.create(ma_giao_dich=gd['ma_giao_dich'], so_tien=gd['so_tien'],
                                  noi_dung=tt_.chuoi(gd['noi_dung'], 300), thoi_gian=tt_.chuoi(gd.get('thoi_gian'), 40),
                                  ket_qua=kq, dang_ky=dk, nguoi_xu_ly=tt_.chuoi(nguoi, 150))
    return kq, dk


def xem_truoc_sao_ke(f):
    try:
        gds, mo_ta = tt_.doc_sao_ke(f)
    except tt_.ThanhToanError as exc:
        raise BoiDuongError(str(exc))
    cfg = _cfg()
    dem = {'KHOP': 0, 'THIEU_TIEN': 0, 'DA_NOP': 0, 'TRUNG': 0, 'KHONG_KHOP': 0}
    items, giu, da_thay = [], [], set()
    cho_nop = set(_cho_nop().values_list('ma_sv', flat=True))
    for gd in gds:
        kq, dk = ('TRUNG', None) if gd['ma_giao_dich'] in da_thay else phan_loai(gd, cfg)
        da_thay.add(gd['ma_giao_dich'])
        dem[kq] += 1
        txt = tt_.khong_dau(gd['noi_dung']).upper()
        lien_quan = (dk is not None or re.search(r'(TH|NN|TA)\s?\d{5}', txt)
                     or bool(cho_nop & set(re.split(r'\D+', txt))))            # có MSSV đang chờ -> cán bộ xem
        if kq in ('KHOP', 'THIEU_TIEN', 'DA_NOP') or (kq == 'KHONG_KHOP' and lien_quan):
            items.append({'ma_giao_dich': gd['ma_giao_dich'], 'so_tien_text': tt_.tien(gd['so_tien']),
                          'noi_dung': gd['noi_dung'][:120], 'thoi_gian': gd['thoi_gian'], 'ket_qua': kq,
                          'ma_dang_ky': dk.ma_dang_ky if dk else '', 'ho_ten': dk.ho_ten if dk else '',
                          'ma_sv': dk.ma_sv if dk else '', 'loai_label': dk.get_loai_display() if dk else '',
                          'phai_nop_text': tt_.tien(phai_nop(dk, cfg)) if dk else ''})
        if kq in ('KHOP', 'THIEU_TIEN', 'DA_NOP'):
            giu.append(gd)
    # Giao dịch không liên quan (lệ phí, khoản thu khác vào tài khoản Trung tâm) chỉ đếm, không hiện và không lưu
    return {'dem': dem, 'items': items, 'tong': len(gds), 'giao_dich': giu, 'cot': mo_ta}


def xac_nhan_sao_ke(gds, nguoi=''):
    cfg = _cfg()
    dem = {'KHOP': 0, 'THIEU_TIEN': 0, 'DA_NOP': 0, 'TRUNG': 0, 'KHONG_KHOP': 0}
    for gd in (gds or [])[:5000]:
        try:
            g = {'ma_giao_dich': tt_.chuoi(gd.get('ma_giao_dich'), 60), 'so_tien': tt_.so_tien(gd.get('so_tien')),
                 'noi_dung': str(gd.get('noi_dung') or '')[:300], 'thoi_gian': tt_.chuoi(gd.get('thoi_gian'), 40)}
        except AttributeError:
            continue
        if not g['ma_giao_dich'] or g['so_tien'] <= 0:
            continue
        kq, _ = ghi_nhan(g, nguoi, cfg)
        dem[kq] += 1
    return dem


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
