"""
Bộ máy rà soát CHUẨN ĐẦU RA – nguồn duy nhất cho mọi màn hình, báo cáo, cảnh báo.

Căn cứ QĐ 1164/QĐ-MĐC (2021), QĐ 2323/QĐ-MĐC (09/10/2025), QĐ 1763/QĐ-MĐC (2026):
- Ngoại ngữ: đạt bậc yêu cầu (mặc định bậc 3; CLC bậc 4; ngành Ngôn ngữ Anh / Trung bậc 5 – cấu hình ở TieuChiCDR).
  Kỳ kiểm tra CĐR NN của Trung tâm công nhận bậc 3 (hoặc bậc ghi trong cột Xếp loại).
- CNTT: Chuẩn kỹ năng CNTT cơ bản (TT 03/2014/TT-BTTTT): đạt kỳ kiểm tra CĐR CNTT hoặc chứng chỉ được công nhận.
- Kết quả kiểm tra có hiệu lực 60 tháng kể từ ngày ban hành quyết định công nhận kết quả
  (đợt thi chưa nhập ngày QĐ thì tính từ ngày kết thúc đợt).
- Chứng chỉ không ghi thời hạn: hiệu lực 60 tháng kể từ ngày cấp. Không công nhận hình thức thi tại nhà (Home Edition).
- Thi Trình độ ngoại ngữ đầu vào (TĐNN) chỉ để phân nhóm, KHÔNG tính chuẩn đầu ra.
- Chứng chỉ phải được Trung tâm xác thực và duyệt (QĐ 1763 Điều 8); chỉ tính chứng chỉ đang được công nhận,
  đúng khóa áp dụng (vd TOEIC 2 kỹ năng chỉ đến K68), cấp từ ngày được công nhận (LanguageCert, OTE, VEPT).
- Chương trình tiên tiến: so ngưỡng điểm theo loại chứng chỉ (IELTS 5.5, TOEIC 660, TOEFL ITP 550, iBT 65).
- Ngành Ngôn ngữ Anh / Trung Quốc: bậc 5 của ngoại ngữ ngành đào tạo (kỳ kiểm tra của Trung tâm là tiếng Anh).

Theo trả lời khảo sát nghiệp vụ lần 1 (12/2026, đã hỏi ý kiến chuyên môn):
- Xét theo MỐC: K69 trở đi có mốc nhận ĐA/KL và mốc công nhận tốt nghiệp; K68 trở về trước chỉ có mốc tốt nghiệp.
  Tiêu chí có thể đặt bậc riêng tại mốc ĐA/KL (CLC: bậc 3 khi nhận ĐA/KL, bậc 4 khi tốt nghiệp).
- Hiệu lực xét tại ngày xét của mốc. Đã được công nhận đạt tại mốc ĐA/KL (đợt xét đã chốt) thì giữ đến khi
  tốt nghiệp, kể cả khi quá 60 tháng (trừ khi mốc tốt nghiệp yêu cầu bậc cao hơn – CLC).
- CT tiên tiến: chỉ nhận chứng chỉ trong danh sách "tương đương" (cờ dung_cho_tien_tien ở danh mục),
  không tính kỳ kiểm tra của Trung tâm (cấu hình ở tiêu chí).

Dữ liệu thi, chứng chỉ thuộc service khác -> lấy qua API (token dịch vụ), tính trong bộ nhớ.
"""
import math
import re
import time
import unicodedata
from datetime import date, datetime

import requests
from django.conf import settings

from .authentication import service_headers

EXAM_API = getattr(settings, 'EXAM_SERVICE_URL', 'http://127.0.0.1:8003/api/')
CERT_API = getattr(settings, 'CERTIFICATE_SERVICE_URL', 'http://127.0.0.1:8004/api/')

TRANG_THAI_LABEL = {
    'DAT': 'Đạt',
    'MIEN': 'Miễn',
    'KHONG_YEU_CAU': 'Không yêu cầu',
    'HET_HAN': 'Đạt nhưng đã hết hạn',
    'CHUA_DAT': 'Chưa đạt',
    'CHUA_THI': 'Chưa thi',
}
DAT_STATES = ('DAT', 'MIEN', 'KHONG_YEU_CAU')
MUC_DO = {0: '', 1: 'LOW', 2: 'MEDIUM', 3: 'HIGH'}
MON = ('nn', 'th')            # CĐR Ngoại ngữ, CĐR Tin học – hai chuẩn xét riêng

_CACHE = {}


# ------------------------------------------------------------------ helpers
def _list(data):
    if isinstance(data, dict):
        data = data.get('results', [])
    return data if isinstance(data, list) else []


class NguonDuLieuLoi(Exception):
    """Exam / Certificate Service không phản hồi – kết quả xét sẽ thiếu dữ liệu."""


def _ten_nguon(url):
    if url.startswith(EXAM_API):
        return 'Exam Service (kết quả thi, bảo lưu)'
    if url.startswith(CERT_API):
        return 'Certificate Service (chứng chỉ)'
    return url


def _get_json(url, params=None, timeout=30, strict=False):
    """strict=True: báo lỗi thay vì trả danh sách rỗng (dùng khi chốt danh sách – không được thiếu dữ liệu)."""
    try:
        resp = requests.get(url, params=params, headers=service_headers(), timeout=timeout)
        if resp.status_code == 200:
            return _list(resp.json())
    except (requests.RequestException, ValueError):
        pass
    if strict:
        raise NguonDuLieuLoi(_ten_nguon(url))
    return []


def kiem_tra_nguon():
    """Danh sách nguồn dữ liệu không phản hồi (rỗng = đủ dữ liệu). Gắn vào kết quả để không gửi cảnh báo / chốt sai."""
    loi = []
    for url in (EXAM_API + 'dotthi/', CERT_API + 'danhmuc/'):
        try:
            _get_json(url, timeout=10, strict=True)
        except NguonDuLieuLoi as exc:
            loi.append(str(exc))
    return loi


def _cached(key, loader, ttl, strict=False):
    item = _CACHE.get(key)
    if item and item[0] > time.time() and not strict:
        return item[1]
    value = loader()
    _CACHE[key] = (time.time() + ttl, value)
    return value


def clear_cache():
    _CACHE.clear()


def parse_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    txt = str(value).strip()[:10]
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    return None


def add_months(d, months):
    if not d:
        return None
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    last = [31, 29 if (y % 4 == 0 and (y % 100 or y % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, last))


def _bo_dau(text):
    text = str(text or '').lower().replace('đ', 'd')
    return ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')


def bac_tu_xep_loai(xep_loai):
    m = re.search(r'bac\s*(\d)', _bo_dau(xep_loai))
    return int(m.group(1)) if m else None


def so_khoa(khoa_hoc):
    m = re.search(r'(\d+)', str(khoa_hoc or ''))
    return int(m.group(1)) if m else None


def nam_hoc_bat_dau(today):
    return today.year if today.month >= 8 else today.year - 1


# ------------------------------------------------------------------ dữ liệu dùng chung
def load_shared(ttl=60, strict=False):
    """Đợt thi, danh mục chứng chỉ, tiêu chí, cấu hình cảnh báo (ít thay đổi)."""
    from .models import TieuChiCDR, CauHinhCanhBao

    dots = _cached('dots', lambda: {d.get('id'): d for d in _get_json(EXAM_API + 'dotthi/', strict=strict)}, ttl, strict)
    danh_muc = _cached('danhmuc', lambda: {d.get('id'): d for d in _get_json(CERT_API + 'danhmuc/', strict=strict)},
                       ttl, strict)
    tieu_chi = list(TieuChiCDR.objects.filter(is_active=True).values(
        'id', 'ten', 'chuong_trinh', 'loai_nganh', 'nganh_id', 'khoa_tu', 'khoa_den',
        'bac_ngoai_ngu', 'bac_ngoai_ngu_moc_dakl', 'tinh_ky_thi_trung_tam', 'chi_chung_chi_tien_tien',
        'yeu_cau_tin_hoc', 'hieu_luc_thang', 'ghi_chu', 'ngon_ngu_yeu_cau', 'nguong_chung_chi'))
    cfg = CauHinhCanhBao.get()
    return {'dots': dots, 'danh_muc': danh_muc, 'tieu_chi': tieu_chi, 'cfg': cfg}


def load_records(sinh_vien_id=None, ttl=30, strict=False):
    """Lịch sử thi + chứng chỉ + bảo lưu điểm, nhóm theo sinh_vien_id."""
    params = {'sinh_vien_id': sinh_vien_id} if sinh_vien_id else None
    key = f'records:{sinh_vien_id or "all"}'

    def _load():
        exams, certs, bao_luu = {}, {}, {}
        for e in _get_json(EXAM_API + 'lichsuthi/', params, timeout=60, strict=strict):
            exams.setdefault(e.get('sinh_vien_id'), []).append(e)
        for c in _get_json(CERT_API + 'chungchi/', params, timeout=60, strict=strict):
            certs.setdefault(c.get('sinh_vien_id'), []).append(c)
        for b in _get_json(EXAM_API + 'baoluudiem/', params, timeout=60, strict=strict):
            bao_luu.setdefault(b.get('sinh_vien_id'), []).append(b)
        return exams, certs, bao_luu
    return _cached(key, _load, ttl, strict)


def ket_qua_moc_map(sinh_vien_ids=None):
    """Kết quả đã được công nhận ĐẠT tại mốc nhận ĐA/KL (danh sách đã chốt), RIÊNG TỪNG MÔN:
    {sv_id: {'nn': {...}, 'th': {...}}}. Đợt CĐR Ngoại ngữ chỉ giữ NN, đợt CĐR Tin học chỉ giữ TH;
    đợt cũ (chưa tách môn) giữ môn nào đạt môn đó. Lấy đợt chốt gần nhất của mỗi môn."""
    from django.db.models import Q
    from .models import DotXetCDR, KetQuaXetCDR
    qs = (KetQuaXetCDR.objects.filter(dot__trang_thai=DotXetCDR.DA_CHOT, dot__loai_moc='DA_KL', sinh_vien__isnull=False)
          .filter(Q(dat_nn=True) | Q(dat_th=True)).select_related('dot').order_by('dot__chot_luc', 'id'))
    if sinh_vien_ids is not None:
        ids = list(sinh_vien_ids)
        if len(ids) <= 500:              # danh sách lớn: tải hết (số SV đã chốt ít hơn nhiều), tránh giới hạn tham số SQL
            qs = qs.filter(sinh_vien_id__in=ids)
    out = {}
    for kq in qs:
        d, mon = kq.du_lieu or {}, kq.dot.mon or ''
        chung = {'dot_id': kq.dot_id, 'ten_dot': kq.dot.ten,
                 'ngay_chot': kq.dot.chot_luc.date().isoformat() if kq.dot.chot_luc else ''}
        sv = out.setdefault(kq.sinh_vien_id, {})
        if kq.dat_nn and mon in ('NN', ''):
            sv['nn'] = dict(chung, nguon=d.get('nguon_nn') or '', bac_yeu_cau_ngoai_ngu=d.get('bac_yeu_cau_ngoai_ngu') or 0)
        if kq.dat_th and mon in ('TH', ''):
            sv['th'] = dict(chung, nguon=d.get('nguon_th') or '')
    return {k: v for k, v in out.items() if v}


def chuan_hoa_ket_qua_moc(kq):
    """Đưa về dạng {'nn': {...}, 'th': {...}}; nhận cả dạng cũ (một bản ghi chung có dat_nn / dat_th)."""
    if not kq:
        return {}
    if 'nn' in kq or 'th' in kq:
        return kq
    chung = {k: kq.get(k) for k in ('dot_id', 'ten_dot', 'ngay_chot')}
    out = {}
    if kq.get('dat_nn'):
        out['nn'] = dict(chung, nguon=kq.get('nguon_nn') or '', bac_yeu_cau_ngoai_ngu=kq.get('bac_yeu_cau_ngoai_ngu') or 0)
    if kq.get('dat_th'):
        out['th'] = dict(chung, nguon=kq.get('nguon_th') or '')
    return out


def nhom_mon(trang_thai):
    """Nhóm của MỘT môn: DAT (đạt / miễn / không yêu cầu), CHUA_DAT (đã thi chưa đạt / hết hạn), CHUA_THI."""
    if trang_thai in DAT_STATES:
        return 'DAT'
    return 'CHUA_DAT' if trang_thai in ('CHUA_DAT', 'HET_HAN') else 'CHUA_THI'


# ------------------------------------------------------------------ tiêu chí
DEFAULT_TIEU_CHI = {'id': None, 'ten': 'Mặc định (QĐ 2323)', 'bac_ngoai_ngu': 3, 'yeu_cau_tin_hoc': True,
                    'hieu_luc_thang': 60, 'ghi_chu': ''}


def _sv_attr(sv, name, default=None):
    return sv.get(name, default) if isinstance(sv, dict) else getattr(sv, name, default)


def chon_tieu_chi(sv, tieu_chi=None):
    """Tiêu chí khớp nhất: ngành (4) > loại ngành (2) > chương trình (1); ngoài khoảng khóa thì bỏ."""
    if tieu_chi is None:
        from .models import TieuChiCDR
        tieu_chi = list(TieuChiCDR.objects.filter(is_active=True).values())
    nganh_id = _sv_attr(sv, 'nganh_id')
    loai_nganh = _sv_attr(sv, 'loai_nganh')
    if loai_nganh is None and not isinstance(sv, dict) and getattr(sv, 'nganh', None):
        loai_nganh = sv.nganh.loai_nganh
    chuong_trinh = _sv_attr(sv, 'chuong_trinh') or 'DAI_TRA'
    khoa = so_khoa(_sv_attr(sv, 'khoa_hoc'))

    best, best_score = None, -1
    for tc in tieu_chi:
        if tc.get('nganh_id') and tc['nganh_id'] != nganh_id:
            continue
        if tc.get('loai_nganh') and tc['loai_nganh'] != loai_nganh:
            continue
        if tc.get('chuong_trinh') and tc['chuong_trinh'] != chuong_trinh:
            continue
        if khoa and tc.get('khoa_tu') and khoa < tc['khoa_tu']:
            continue
        if khoa and tc.get('khoa_den') and khoa > tc['khoa_den']:
            continue
        score = (4 if tc.get('nganh_id') else 0) + (2 if tc.get('loai_nganh') else 0) + (1 if tc.get('chuong_trinh') else 0)
        if score > best_score or (score == best_score and tc['bac_ngoai_ngu'] > best['bac_ngoai_ngu']):
            best, best_score = tc, score
    return best or DEFAULT_TIEU_CHI


# ------------------------------------------------------------------ đánh giá
MOC_LABEL = {'DA_KL': 'Trước khi nhận ĐA/KL', 'TOT_NGHIEP': 'Trước khi công nhận tốt nghiệp'}
MOC_TEN = {'DA_KL': 'Xét nhận ĐA/KL', 'TOT_NGHIEP': 'Xét công nhận tốt nghiệp'}


def _ngay_hieu_luc_thi(exam, dots):
    dot = dots.get(exam.get('dot_thi')) or {}
    return (parse_date(dot.get('ngay_qd_cong_nhan')) or parse_date(dot.get('ngay_ket_thuc'))
            or parse_date(dot.get('ngay_bat_dau')))


def _co_diem(exam):
    return exam.get('diem_tong') is not None or bool(exam.get('xep_loai'))


def _vang(exam):
    return 'vang thi' in _bo_dau(exam.get('xep_loai'))


def _qd_text(so, ngay):
    ngay = parse_date(ngay)
    parts = [str(so).strip()] if so else []
    if ngay:
        parts.append(ngay.strftime('%d/%m/%Y'))
    return ', '.join(parts)


def _danh_gia_mon(mon, loai_cc, bac_yeu_cau, exams, certs, dots, danh_muc, hieu_luc, today, tc=None, khoa=None):
    """Đánh giá một môn. Trả dict: trang_thai, nguon, han, hinh_thuc, qd, so_lan_thi, so_lan_truot, cc_cho_duyet."""
    tc = tc or {}
    ngon_ngu = tc.get('ngon_ngu_yeu_cau') or ''
    nguong = tc.get('nguong_chung_chi') or {}
    tinh_ky_thi = not (mon == 'CDR_NGOAI_NGU' and tc.get('tinh_ky_thi_trung_tam') is False)
    chi_cc_tien_tien = loai_cc == 'NGOAI_NGU' and bool(tc.get('chi_chung_chi_tien_tien'))
    hop_le, het_han = [], []
    so_lan_thi = so_lan_truot = 0
    for e in exams:
        if e.get('mon_thi') != mon or not _co_diem(e):
            continue
        dot = dots.get(e.get('dot_thi')) or {}
        if dot.get('thi_thu'):
            continue                     # thi thử không tính chuẩn đầu ra
        if _vang(e) or not tinh_ky_thi:
            continue                     # CT tiên tiến: không tính kỳ kiểm tra của Trung tâm
        so_lan_thi += 1
        if not e.get('ket_qua_dat'):
            so_lan_truot += 1
            continue
        bac = bac_tu_xep_loai(e.get('xep_loai')) or (3 if mon == 'CDR_NGOAI_NGU' else 1)
        if mon == 'CDR_NGOAI_NGU' and ngon_ngu and ngon_ngu != 'Anh':
            continue                     # kỳ kiểm tra của Trung tâm là tiếng Anh
        if mon == 'CDR_NGOAI_NGU' and bac < bac_yeu_cau:
            continue                     # đạt bậc thấp hơn yêu cầu của ngành/chương trình
        goc = _ngay_hieu_luc_thi(e, dots)
        han = add_months(goc, hieu_luc) if goc else None
        nguon = f"Kỳ kiểm tra {dot.get('ten_dot') or ''}".strip() + (f" ({e.get('diem_tong'):g} điểm)" if e.get('diem_tong') is not None else '')
        item = {'han': han, 'nguon': nguon, 'hinh_thuc': 'Kỳ kiểm tra của Trung tâm',
                'qd': _qd_text(dot.get('so_qd_cong_nhan'), dot.get('ngay_qd_cong_nhan'))}
        (hop_le if (han is None or han >= today) else het_han).append(item)

    co_cc_cho_duyet = False
    for c in certs:
        dm = c.get('danh_muc') if isinstance(c.get('danh_muc'), dict) else danh_muc.get(c.get('danh_muc')) or {}
        if (dm.get('loai') or '') != loai_cc:
            continue
        if c.get('trang_thai') == 'CHO':
            co_cc_cho_duyet = True
            continue
        if c.get('trang_thai') != 'DAT':
            continue
        if 'home' in _bo_dau(c.get('hinh_thuc_thi')):
            continue                     # QĐ 2323: không công nhận Home Edition
        if dm.get('is_active') is False:
            continue                     # danh mục không còn được công nhận
        if khoa and dm.get('khoa_tu') and khoa < int(dm['khoa_tu']):
            continue
        if khoa and dm.get('khoa_den') and khoa > int(dm['khoa_den']):
            continue                     # vd TOEIC 2 kỹ năng chỉ áp dụng đến K68 (QĐ 2323 Điều 2)
        cong_nhan_tu, ngay_cap = parse_date(dm.get('cong_nhan_tu')), parse_date(c.get('ngay_cap'))
        if cong_nhan_tu and ngay_cap and ngay_cap < cong_nhan_tu:
            continue                     # LanguageCert, OTE từ 29/5/2026; VEPT từ 15/1/2026 (QĐ 1763)
        if loai_cc == 'NGOAI_NGU':
            if ngon_ngu and (dm.get('ngon_ngu') or 'Anh') != ngon_ngu:
                continue
            if chi_cc_tien_tien and not dm.get('dung_cho_tien_tien'):
                continue                 # CT tiên tiến: chỉ chứng chỉ trong danh sách tương đương
            nhom = dm.get('nhom') or ''
            if nguong and nhom in nguong and c.get('diem_so') not in (None, ''):
                if float(c['diem_so']) < float(nguong[nhom]):
                    continue             # chương trình tiên tiến: so đúng ngưỡng điểm của loại chứng chỉ
            elif int(dm.get('bac') or 0) < bac_yeu_cau:
                continue
        han = None if dm.get('vo_thoi_han') else (
            parse_date(c.get('ngay_het_han')) or add_months(parse_date(c.get('ngay_cap')), hieu_luc))
        nguon = f"Chứng chỉ {dm.get('ten_danh_muc') or ''}".strip() + (
            f" ({c['diem_so']:g})" if isinstance(c.get('diem_so'), (int, float)) and c.get('diem_so') else '')
        item = {'han': han, 'nguon': nguon, 'hinh_thuc': 'Văn bằng' if dm.get('vo_thoi_han') else 'Chứng chỉ',
                'qd': _qd_text(c.get('so_qd_cong_nhan'), c.get('ngay_qd_cong_nhan'))}
        (hop_le if (han is None or han >= today) else het_han).append(item)

    kq = {'so_lan_thi': so_lan_thi, 'so_lan_truot': so_lan_truot, 'cc_cho_duyet': co_cc_cho_duyet,
          'nguon': '', 'han': None, 'hinh_thuc': '', 'qd': ''}
    if hop_le:
        kq.update(max(hop_le, key=lambda x: x['han'] or date.max), trang_thai='DAT')
    elif het_han:
        kq.update(max(het_han, key=lambda x: x['han'] or date.min), trang_thai='HET_HAN')
    else:
        kq['trang_thai'] = 'CHUA_DAT' if so_lan_thi else 'CHUA_THI'
    return kq


def xac_dinh_moc(khoa, moc=None, ket_qua_moc=None):
    """Mốc xét: K68 trở về trước chỉ có mốc tốt nghiệp. K69 trở đi: theo yêu cầu, mặc định là mốc kế tiếp
    (chưa được công nhận đạt tại mốc ĐA/KL -> DA_KL; đã công nhận -> TOT_NGHIEP)."""
    if not khoa:
        return ''
    if khoa < 69:
        return 'TOT_NGHIEP'
    if moc in MOC_LABEL:
        return moc
    return 'TOT_NGHIEP' if ket_qua_moc else 'DA_KL'


def _bao_luu_text(records, loai, today):
    out = []
    for b in records or []:
        if b.get('loai') != loai or (b.get('trang_thai') or 'ACTIVE') != 'ACTIVE':
            continue
        han = parse_date(b.get('ngay_het_han'))
        if han and han < today:
            continue
        phan = (b.get('danh_sach_phan') or '').strip() or 'Có phần bảo lưu'
        out.append(phan + (f" (đến {han.strftime('%d/%m/%Y')})" if han else ''))
    return '; '.join(out)


def evaluate(sv, exams, certs, shared, today=None, moc=None, ket_qua_moc=None, bao_luu=None):
    """sv: dict (values) hoặc model SinhVien. moc: 'DA_KL' | 'TOT_NGHIEP' | None (mốc kế tiếp của SV).
    ket_qua_moc: kết quả đã công nhận đạt tại mốc ĐA/KL (ket_qua_moc_map). today: ngày xét."""
    today = today or date.today()
    tc = chon_tieu_chi(sv, shared['tieu_chi'])
    cfg = shared['cfg']
    hieu_luc = tc.get('hieu_luc_thang') or 60
    khoa = so_khoa(_sv_attr(sv, 'khoa_hoc'))
    kq_moc = chuan_hoa_ket_qua_moc(ket_qua_moc)
    moc_th = xac_dinh_moc(khoa, moc, kq_moc.get('th'))   # mốc kế tiếp xét riêng từng môn
    moc = xac_dinh_moc(khoa, moc, kq_moc.get('nn'))
    bac = tc.get('bac_ngoai_ngu') or 3
    if moc == 'DA_KL' and tc.get('bac_ngoai_ngu_moc_dakl'):
        bac = tc['bac_ngoai_ngu_moc_dakl']

    mien_ca_hai = bool(_sv_attr(sv, 'da_mien_cdr'))
    nn = _danh_gia_mon('CDR_NGOAI_NGU', 'NGOAI_NGU', bac, exams, certs, shared['dots'], shared['danh_muc'], hieu_luc,
                       today, tc, khoa)
    th = _danh_gia_mon('CDR_TIN_HOC', 'TIN_HOC', 0, exams, certs, shared['dots'], shared['danh_muc'], hieu_luc,
                       today, tc, khoa)

    # E1: đã công nhận đạt tại mốc ĐA/KL (danh sách của môn đó đã chốt) thì giữ đến khi tốt nghiệp, kể cả quá 60 tháng;
    # riêng NN chỉ giữ khi mốc tốt nghiệp không đòi bậc cao hơn (CLC: bậc 4 xét riêng).
    def nhan(k):
        t = f"Đạt tại mốc nhận ĐA/KL ({k.get('ten_dot') or ''}"
        if k.get('ngay_chot'):
            t += f", chốt {parse_date(k['ngay_chot']).strftime('%d/%m/%Y')}"
        return f"{t}): {k.get('nguon') or ''}".rstrip(': ')

    giu_nn = giu_th = False
    k_nn, k_th = kq_moc.get('nn'), kq_moc.get('th')
    if moc == 'TOT_NGHIEP' and k_nn and nn['trang_thai'] != 'DAT' and int(k_nn.get('bac_yeu_cau_ngoai_ngu') or 0) >= bac:
        giu_nn = True
        nn.update(trang_thai='DAT', han=None, hinh_thuc='Giữ kết quả tại mốc ĐA/KL', qd='', nguon=nhan(k_nn))
    if moc_th == 'TOT_NGHIEP' and k_th and th['trang_thai'] != 'DAT':
        giu_th = True
        th.update(trang_thai='DAT', han=None, hinh_thuc='Giữ kết quả tại mốc ĐA/KL', qd='', nguon=nhan(k_th))

    tt_nn, nguon_nn, han_nn = nn['trang_thai'], nn['nguon'], nn['han']
    tt_th, nguon_th, han_th = th['trang_thai'], th['nguon'], th['han']
    ht_nn, qd_nn, ht_th, qd_th = nn['hinh_thuc'], nn['qd'], th['hinh_thuc'], th['qd']
    if mien_ca_hai or _sv_attr(sv, 'mien_ngoai_ngu'):
        tt_nn, nguon_nn, han_nn = 'MIEN', _sv_attr(sv, 'ly_do_mien') or 'Được miễn', None
        ht_nn, qd_nn, giu_nn = 'Miễn', _sv_attr(sv, 'so_qd_mien') or '', False
    if mien_ca_hai or _sv_attr(sv, 'mien_tin_hoc'):
        tt_th, nguon_th, han_th = 'MIEN', _sv_attr(sv, 'ly_do_mien') or 'Được miễn', None
        ht_th, qd_th, giu_th = 'Miễn', _sv_attr(sv, 'so_qd_mien') or '', False
    elif not tc.get('yeu_cau_tin_hoc', True):
        tt_th, nguon_th, han_th = 'KHONG_YEU_CAU', 'Đối tượng không yêu cầu chuẩn CNTT', None
        ht_th, qd_th, giu_th = 'Không yêu cầu', '', False

    dat_nn, dat_th = tt_nn in DAT_STATES, tt_th in DAT_STATES

    # ---- năm học, nhóm, nguy cơ
    nam_nhap = _sv_attr(sv, 'nam_nhap_hoc')
    nam_thu = (nam_hoc_bat_dau(today) - int(nam_nhap) + 1) if nam_nhap else None
    thoi_gian = _sv_attr(sv, 'thoi_gian_dao_tao_nam')
    if thoi_gian is None and not isinstance(sv, dict) and getattr(sv, 'nganh', None):
        thoi_gian = sv.nganh.thoi_gian_dao_tao_nam
    so_nam = math.ceil(float(thoi_gian or 4))
    nam_cuoi = bool(nam_thu and nam_thu >= so_nam)

    nhom_nn, nhom_th = nhom_mon(tt_nn), nhom_mon(tt_th)
    # (tương thích API cũ) nhóm gộp – màn hình không dùng nữa, CĐR NN và CĐR Tin học xét riêng
    if dat_nn and dat_th:
        nhom = 'DAT'
    elif 'CHUA_DAT' in (nhom_nn, nhom_th):
        nhom = 'CHUA_DAT'
    else:
        nhom = 'CHUA_THI'

    ly = {'nn': [], 'th': []}
    md = {'nn': 0, 'th': 0}    # 1 thấp, 2 trung bình, 3 cao
    ten_mon = {'nn': 'ngoại ngữ', 'th': 'CNTT'}
    for key, tt, so_thi, so_truot, han in (('nn', tt_nn, nn['so_lan_thi'], nn['so_lan_truot'], han_nn),
                                           ('th', tt_th, th['so_lan_thi'], th['so_lan_truot'], han_th)):
        if tt in DAT_STATES:
            if tt == 'DAT' and han and add_months(today, cfg.thang_sap_het_han) >= han:
                ly[key].append(f"Kết quả CĐR {ten_mon[key]} hết hạn ngày {han.strftime('%d/%m/%Y')}")
                md[key] = max(md[key], 2)
            continue
        if tt == 'HET_HAN':
            ly[key].append(f"Kết quả CĐR {ten_mon[key]} đã hết hạn ({han.strftime('%d/%m/%Y') if han else ''})")
            md[key] = max(md[key], 3)
        if so_truot >= cfg.so_lan_truot:
            ly[key].append(f"Trượt CĐR {ten_mon[key]} {so_truot} lần")
            md[key] = max(md[key], 2)
        if so_thi == 0 and nam_thu and nam_thu >= cfg.nam_thu_canh_bao:
            ly[key].append(f"Năm thứ {nam_thu} chưa thi CĐR {ten_mon[key]}")
            md[key] = max(md[key], 1)
    if cfg.canh_bao_nam_cuoi and nam_cuoi:
        for key, dat in (('nn', dat_nn), ('th', dat_th)):
            if not dat:
                ly[key].insert(0, f'Năm cuối chưa đạt CĐR {ten_mon[key]}')
                md[key] = 3
    ly_do, muc_do = ly['nn'] + ly['th'], max(md.values())

    # QĐ 2323 Điều 2: từ K69 phải đạt CĐR trước khi nhận Đồ án/Khóa luận; K68 trở về trước: trước khi công nhận tốt nghiệp (QĐ 1164 Đ2)
    if khoa and khoa >= 69:
        quy_dinh = 'QĐ 2323/2025 Điều 2: đạt trước khi nhận ĐA/KL; CLC bậc 4 khi công nhận tốt nghiệp'
    elif khoa:
        quy_dinh = 'QĐ 1164/2021 Điều 2: đạt trước khi công nhận tốt nghiệp'
    else:
        quy_dinh = ''
    ho_so = [txt for flag, txt in ((nn['cc_cho_duyet'], 'Chứng chỉ NN chờ xác thực'),
                                   (th['cc_cho_duyet'], 'Chứng chỉ CNTT chờ xác thực')) if flag]
    return {
        'bac_yeu_cau_ngoai_ngu': bac,
        'bac_tot_nghiep': tc.get('bac_ngoai_ngu') or 3,      # bậc phải có khi công nhận tốt nghiệp (CLC: 4)
        'moc': moc,
        'moc_cdr': MOC_LABEL.get(moc, ''),
        'moc_ten': MOC_TEN.get(moc, ''),
        'ngay_xet': today.isoformat(),
        'quy_dinh_ap_dung': quy_dinh,
        'yeu_cau_tin_hoc': tc.get('yeu_cau_tin_hoc', True),
        'hieu_luc_thang': hieu_luc,
        'tieu_chi': tc.get('ten'),
        'trang_thai_nn': tt_nn, 'trang_thai_nn_label': TRANG_THAI_LABEL[tt_nn],
        'nguon_nn': nguon_nn, 'han_nn': han_nn.isoformat() if han_nn else None,
        'hinh_thuc_nn': ht_nn, 'qd_nn': qd_nn, 'giu_ket_qua_moc_nn': giu_nn,
        'so_lan_thi_nn': nn['so_lan_thi'], 'so_lan_truot_nn': nn['so_lan_truot'], 'cc_nn_cho_duyet': nn['cc_cho_duyet'],
        'bao_luu_nn': _bao_luu_text(bao_luu, 'NN', today),
        'trang_thai_th': tt_th, 'trang_thai_th_label': TRANG_THAI_LABEL[tt_th],
        'nguon_th': nguon_th, 'han_th': han_th.isoformat() if han_th else None,
        'hinh_thuc_th': ht_th, 'qd_th': qd_th, 'giu_ket_qua_moc_th': giu_th,
        'so_lan_thi_th': th['so_lan_thi'], 'so_lan_truot_th': th['so_lan_truot'], 'cc_th_cho_duyet': th['cc_cho_duyet'],
        'bao_luu_th': _bao_luu_text(bao_luu, 'TH', today),
        'ho_so_cho': '; '.join(ho_so),
        'dat_nn': dat_nn, 'dat_th': dat_th, 'dat_chuan_dau_ra': dat_nn and dat_th,
        'nhom': nhom,
        'nhom_nn': nhom_nn, 'nhom_th': nhom_th, 'moc_th': moc_th,
        'nam_thu': nam_thu, 'nam_cuoi': nam_cuoi,
        'nguy_co': bool(ly_do), 'muc_do': MUC_DO[muc_do],
        'ly_do_nguy_co': ly_do,
        'nguy_co_nn': bool(ly['nn']), 'muc_do_nn': MUC_DO[md['nn']], 'ly_do_nn': ly['nn'],
        'nguy_co_th': bool(ly['th']), 'muc_do_th': MUC_DO[md['th']], 'ly_do_th': ly['th'],
    }


def evaluate_one(sv, today=None, moc=None):
    shared = load_shared()
    exams, certs, bao_luu = load_records(sv.id)
    return evaluate(sv, exams.get(sv.id, []), certs.get(sv.id, []), shared, today, moc,
                    ket_qua_moc_map([sv.id]).get(sv.id), bao_luu.get(sv.id, []))


SV_FIELDS = ('id', 'ma_sv', 'ho_ten', 'email_truong', 'email_ca_nhan', 'so_dien_thoai', 'lop', 'khoa_id',
             'khoa__ten_khoa', 'nganh_id', 'nganh__ten_nganh', 'nganh__loai_nganh', 'nganh__thoi_gian_dao_tao_nam',
             'khoa_hoc', 'nam_nhap_hoc', 'chuong_trinh', 'he_dao_tao', 'da_mien_cdr', 'mien_ngoai_ngu',
             'mien_tin_hoc', 'ly_do_mien', 'so_qd_mien')


def evaluate_queryset(qs, today=None, moc=None, strict=False):
    """Đánh giá nhiều sinh viên: tải dữ liệu thi + chứng chỉ + bảo lưu một lần.
    strict=True: Exam / Certificate Service không phản hồi thì báo NguonDuLieuLoi (không trả kết quả thiếu)."""
    shared = load_shared(strict=strict)
    exams, certs, bao_luu = load_records(strict=strict)
    values = list(qs.values(*SV_FIELDS))
    giu = ket_qua_moc_map([v['id'] for v in values]) if values else {}
    rows = []
    for v in values:
        v['ten_khoa'] = v.pop('khoa__ten_khoa')
        v['ten_nganh'] = v.pop('nganh__ten_nganh')
        v['loai_nganh'] = v.pop('nganh__loai_nganh')
        v['thoi_gian_dao_tao_nam'] = v.pop('nganh__thoi_gian_dao_tao_nam')
        v.update(evaluate(v, exams.get(v['id'], []), certs.get(v['id'], []), shared, today, moc,
                          giu.get(v['id']), bao_luu.get(v['id'], [])))
        rows.append(v)
    return rows
