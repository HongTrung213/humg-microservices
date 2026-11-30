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

_CACHE = {}


# ------------------------------------------------------------------ helpers
def _list(data):
    if isinstance(data, dict):
        data = data.get('results', [])
    return data if isinstance(data, list) else []


def _get_json(url, params=None, timeout=30):
    try:
        resp = requests.get(url, params=params, headers=service_headers(), timeout=timeout)
        if resp.status_code == 200:
            return _list(resp.json())
    except requests.RequestException:
        pass
    return []


def _cached(key, loader, ttl):
    item = _CACHE.get(key)
    if item and item[0] > time.time():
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
def load_shared(ttl=60):
    """Đợt thi, danh mục chứng chỉ, tiêu chí, cấu hình cảnh báo (ít thay đổi)."""
    from .models import TieuChiCDR, CauHinhCanhBao

    dots = _cached('dots', lambda: {d.get('id'): d for d in _get_json(EXAM_API + 'dotthi/')}, ttl)
    danh_muc = _cached('danhmuc', lambda: {d.get('id'): d for d in _get_json(CERT_API + 'danhmuc/')}, ttl)
    tieu_chi = list(TieuChiCDR.objects.filter(is_active=True).values(
        'id', 'ten', 'chuong_trinh', 'loai_nganh', 'nganh_id', 'khoa_tu', 'khoa_den',
        'bac_ngoai_ngu', 'yeu_cau_tin_hoc', 'hieu_luc_thang', 'ghi_chu', 'ngon_ngu_yeu_cau', 'nguong_chung_chi'))
    cfg = CauHinhCanhBao.get()
    return {'dots': dots, 'danh_muc': danh_muc, 'tieu_chi': tieu_chi, 'cfg': cfg}


def load_records(sinh_vien_id=None, ttl=30):
    """Lịch sử thi + chứng chỉ, nhóm theo sinh_vien_id."""
    params = {'sinh_vien_id': sinh_vien_id} if sinh_vien_id else None
    key = f'records:{sinh_vien_id or "all"}'

    def _load():
        exams, certs = {}, {}
        for e in _get_json(EXAM_API + 'lichsuthi/', params, timeout=60):
            exams.setdefault(e.get('sinh_vien_id'), []).append(e)
        for c in _get_json(CERT_API + 'chungchi/', params, timeout=60):
            certs.setdefault(c.get('sinh_vien_id'), []).append(c)
        return exams, certs
    return _cached(key, _load, ttl)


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
def _ngay_hieu_luc_thi(exam, dots):
    dot = dots.get(exam.get('dot_thi')) or {}
    return (parse_date(dot.get('ngay_qd_cong_nhan')) or parse_date(dot.get('ngay_ket_thuc'))
            or parse_date(dot.get('ngay_bat_dau')))


def _co_diem(exam):
    return exam.get('diem_tong') is not None or bool(exam.get('xep_loai'))


def _vang(exam):
    return 'vang thi' in _bo_dau(exam.get('xep_loai'))


def _danh_gia_mon(mon, loai_cc, bac_yeu_cau, exams, certs, dots, danh_muc, hieu_luc, today, tc=None, khoa=None):
    """Trả (trang_thai, nguon, han, so_lan_thi, so_lan_truot, co_cc_cho_duyet)."""
    tc = tc or {}
    ngon_ngu = tc.get('ngon_ngu_yeu_cau') or ''
    nguong = tc.get('nguong_chung_chi') or {}
    hop_le, het_han = [], []
    so_lan_thi = so_lan_truot = 0
    for e in exams:
        if e.get('mon_thi') != mon or not _co_diem(e):
            continue
        if (dots.get(e.get('dot_thi')) or {}).get('thi_thu'):
            continue                     # thi thử không tính chuẩn đầu ra
        if _vang(e):
            continue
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
        dot = dots.get(e.get('dot_thi')) or {}
        nguon = f"Kỳ kiểm tra {dot.get('ten_dot') or ''}".strip() + (f" ({e.get('diem_tong'):g} điểm)" if e.get('diem_tong') is not None else '')
        (hop_le if (han is None or han >= today) else het_han).append((han, nguon))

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
        (hop_le if (han is None or han >= today) else het_han).append((han, nguon))

    if hop_le:
        han, nguon = max(hop_le, key=lambda x: x[0] or date.max)
        return 'DAT', nguon, han, so_lan_thi, so_lan_truot, co_cc_cho_duyet
    if het_han:
        han, nguon = max(het_han, key=lambda x: x[0] or date.min)
        return 'HET_HAN', nguon, han, so_lan_thi, so_lan_truot, co_cc_cho_duyet
    if so_lan_thi:
        return 'CHUA_DAT', '', None, so_lan_thi, so_lan_truot, co_cc_cho_duyet
    return 'CHUA_THI', '', None, so_lan_thi, so_lan_truot, co_cc_cho_duyet


def evaluate(sv, exams, certs, shared, today=None):
    """sv: dict (values) hoặc model SinhVien."""
    today = today or date.today()
    tc = chon_tieu_chi(sv, shared['tieu_chi'])
    cfg = shared['cfg']
    hieu_luc = tc.get('hieu_luc_thang') or 60
    bac = tc.get('bac_ngoai_ngu') or 3

    mien_ca_hai = bool(_sv_attr(sv, 'da_mien_cdr'))
    khoa = so_khoa(_sv_attr(sv, 'khoa_hoc'))
    nn = _danh_gia_mon('CDR_NGOAI_NGU', 'NGOAI_NGU', bac, exams, certs, shared['dots'], shared['danh_muc'], hieu_luc,
                       today, tc, khoa)
    th = _danh_gia_mon('CDR_TIN_HOC', 'TIN_HOC', 0, exams, certs, shared['dots'], shared['danh_muc'], hieu_luc,
                       today, tc, khoa)
    tt_nn, nguon_nn, han_nn = nn[0], nn[1], nn[2]
    tt_th, nguon_th, han_th = th[0], th[1], th[2]
    if mien_ca_hai or _sv_attr(sv, 'mien_ngoai_ngu'):
        tt_nn, nguon_nn, han_nn = 'MIEN', _sv_attr(sv, 'ly_do_mien') or 'Được miễn', None
    if mien_ca_hai or _sv_attr(sv, 'mien_tin_hoc'):
        tt_th, nguon_th, han_th = 'MIEN', _sv_attr(sv, 'ly_do_mien') or 'Được miễn', None
    elif not tc.get('yeu_cau_tin_hoc', True):
        tt_th, nguon_th, han_th = 'KHONG_YEU_CAU', 'Đối tượng không yêu cầu chuẩn CNTT', None

    dat_nn, dat_th = tt_nn in DAT_STATES, tt_th in DAT_STATES

    # ---- năm học, nhóm, nguy cơ
    nam_nhap = _sv_attr(sv, 'nam_nhap_hoc')
    nam_thu = (nam_hoc_bat_dau(today) - int(nam_nhap) + 1) if nam_nhap else None
    thoi_gian = _sv_attr(sv, 'thoi_gian_dao_tao_nam')
    if thoi_gian is None and not isinstance(sv, dict) and getattr(sv, 'nganh', None):
        thoi_gian = sv.nganh.thoi_gian_dao_tao_nam
    so_nam = math.ceil(float(thoi_gian or 4))
    nam_cuoi = bool(nam_thu and nam_thu >= so_nam)

    if dat_nn and dat_th:
        nhom = 'DAT'
    elif tt_nn in ('CHUA_DAT', 'HET_HAN') or tt_th in ('CHUA_DAT', 'HET_HAN'):
        nhom = 'CHUA_DAT'
    else:
        nhom = 'CHUA_THI'

    ly_do, muc_do = [], 0      # 1 thấp, 2 trung bình, 3 cao
    ten_mon = {'nn': 'ngoại ngữ', 'th': 'CNTT'}
    for key, tt, so_thi, so_truot, han in (('nn', tt_nn, nn[3], nn[4], han_nn), ('th', tt_th, th[3], th[4], han_th)):
        if tt in DAT_STATES:
            if tt == 'DAT' and han and add_months(today, cfg.thang_sap_het_han) >= han:
                ly_do.append(f"Kết quả CĐR {ten_mon[key]} hết hạn ngày {han.strftime('%d/%m/%Y')}")
                muc_do = max(muc_do, 2)
            continue
        if tt == 'HET_HAN':
            ly_do.append(f"Kết quả CĐR {ten_mon[key]} đã hết hạn ({han.strftime('%d/%m/%Y') if han else ''})")
            muc_do = max(muc_do, 3)
        if so_truot >= cfg.so_lan_truot:
            ly_do.append(f"Trượt CĐR {ten_mon[key]} {so_truot} lần")
            muc_do = max(muc_do, 2)
        if so_thi == 0 and nam_thu and nam_thu >= cfg.nam_thu_canh_bao:
            ly_do.append(f"Năm thứ {nam_thu} chưa thi CĐR {ten_mon[key]}")
            muc_do = max(muc_do, 1)
    if cfg.canh_bao_nam_cuoi and nam_cuoi and not (dat_nn and dat_th):
        ly_do.insert(0, 'Năm cuối chưa đạt chuẩn đầu ra')
        muc_do = 3

    # QĐ 2323 Điều 2: từ K69 phải đạt CĐR trước khi nhận Đồ án/Khóa luận; K68 trở về trước: trước khi công nhận tốt nghiệp (QĐ 1164 Đ2)
    moc_cdr = 'Trước khi nhận ĐA/KL' if (khoa and khoa >= 69) else ('Trước khi công nhận tốt nghiệp' if khoa else '')
    return {
        'bac_yeu_cau_ngoai_ngu': bac,
        'moc_cdr': moc_cdr,
        'yeu_cau_tin_hoc': tc.get('yeu_cau_tin_hoc', True),
        'hieu_luc_thang': hieu_luc,
        'tieu_chi': tc.get('ten'),
        'trang_thai_nn': tt_nn, 'trang_thai_nn_label': TRANG_THAI_LABEL[tt_nn],
        'nguon_nn': nguon_nn, 'han_nn': han_nn.isoformat() if han_nn else None,
        'so_lan_thi_nn': nn[3], 'so_lan_truot_nn': nn[4], 'cc_nn_cho_duyet': nn[5],
        'trang_thai_th': tt_th, 'trang_thai_th_label': TRANG_THAI_LABEL[tt_th],
        'nguon_th': nguon_th, 'han_th': han_th.isoformat() if han_th else None,
        'so_lan_thi_th': th[3], 'so_lan_truot_th': th[4], 'cc_th_cho_duyet': th[5],
        'dat_nn': dat_nn, 'dat_th': dat_th, 'dat_chuan_dau_ra': dat_nn and dat_th,
        'nhom': nhom,
        'nam_thu': nam_thu, 'nam_cuoi': nam_cuoi,
        'nguy_co': bool(ly_do), 'muc_do': {0: '', 1: 'LOW', 2: 'MEDIUM', 3: 'HIGH'}[muc_do],
        'ly_do_nguy_co': ly_do,
    }


def evaluate_one(sv, today=None):
    shared = load_shared()
    exams, certs = load_records(sv.id)
    return evaluate(sv, exams.get(sv.id, []), certs.get(sv.id, []), shared, today)


SV_FIELDS = ('id', 'ma_sv', 'ho_ten', 'email_truong', 'email_ca_nhan', 'so_dien_thoai', 'lop', 'khoa_id',
             'khoa__ten_khoa', 'nganh_id', 'nganh__ten_nganh', 'nganh__loai_nganh', 'nganh__thoi_gian_dao_tao_nam',
             'khoa_hoc', 'nam_nhap_hoc', 'chuong_trinh', 'he_dao_tao', 'da_mien_cdr', 'mien_ngoai_ngu',
             'mien_tin_hoc', 'ly_do_mien')


def evaluate_queryset(qs, today=None):
    """Đánh giá nhiều sinh viên: tải dữ liệu thi + chứng chỉ một lần."""
    shared = load_shared()
    exams, certs = load_records()
    rows = []
    for v in qs.values(*SV_FIELDS):
        v['ten_khoa'] = v.pop('khoa__ten_khoa')
        v['ten_nganh'] = v.pop('nganh__ten_nganh')
        v['loai_nganh'] = v.pop('nganh__loai_nganh')
        v['thoi_gian_dao_tao_nam'] = v.pop('nganh__thoi_gian_dao_tao_nam')
        v.update(evaluate(v, exams.get(v['id'], []), certs.get(v['id'], []), shared, today))
        rows.append(v)
    return rows
