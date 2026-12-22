"""Đọc lịch thi và kết quả thi của sinh viên từ hệ thống kqt.cfi.humg.edu.vn.

Hợp đồng API (đề xuất với bên kqt, chỉ đọc, máy chủ gọi máy chủ):
    GET {KQT_API_URL}/sinh-vien/{mssv}
    Header: X-Api-Key: {KQT_API_KEY}
    Trả về: {"lich_thi": [...], "ket_qua": [...]}
        lich_thi: loai_ky_thi, dot, ngay_thi, ca_thi, phong_thi, ngay_thi_noi, ca_thi_noi, phong_thi_noi,
                  bao_luu, phan_bao_luu, ghi_chu
        ket_qua:  loai_ky_thi, dot, nghe, doc, viet, noi | diem_trac_nghiem, diem_thuc_hanh,
                  diem_tong, ket_qua, ghi_chu, hieu_luc_den

Tên trường chưa chốt với bên kqt nên mỗi trường nhận vài cách viết (xem _lay). Khi bên kqt chốt, chỉ cần sửa file này.
Chưa cấu hình KQT_API_URL, hoặc kqt lỗi / quá thời gian: trả None để trang dùng dữ liệu nội bộ như trước.
"""
import logging
import re
import unicodedata

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)
NGUON = 'kqt'


def da_ket_noi():
    return bool(getattr(settings, 'KQT_API_URL', ''))


def trang_tra_cuu():
    return getattr(settings, 'KQT_URL', '') or ''


def _khoa(text):
    text = unicodedata.normalize('NFD', str(text or '').lower().replace('đ', 'd'))
    return re.sub(r'[^a-z0-9]', '', ''.join(c for c in text if unicodedata.category(c) != 'Mn'))


def _lay(row, *ten):
    """Giá trị đầu tiên khác rỗng theo các tên có thể có (không phân biệt hoa thường, dấu, gạch)."""
    bang = {_khoa(k): v for k, v in (row or {}).items()}
    for t in ten:
        v = bang.get(_khoa(t))
        if v not in (None, ''):
            return v
    return None


def _so(v):
    if v in (None, ''):
        return None
    try:
        return float(str(v).replace(',', '.'))
    except ValueError:
        return None


def mon_thi(loai):
    """Loại kỳ thi của kqt -> mã môn thi dùng trong phần mềm."""
    k = _khoa(loai)
    if not k:
        return ''
    if 'tatc' in k:
        return 'TATC'
    if 'tdnn' in k or 'trinhdo' in k or 'dauvao' in k:
        return 'TA_DAU_VAO'
    if 'cntt' in k or 'tinhoc' in k or k in ('cdrth', 'th'):
        return 'CDR_TIN_HOC'
    if 'ngoaingu' in k or k in ('cdrnn', 'nn') or 'tienganh' in k:
        return 'CDR_NGOAI_NGU'
    return ''


TEN_MON = {'TA_DAU_VAO': 'Trình độ ngoại ngữ (TĐNN)', 'CDR_NGOAI_NGU': 'CĐR Ngoại ngữ', 'CDR_TIN_HOC': 'CĐR CNTT',
           'TATC': 'Tiếng Anh tăng cường (TATC)'}


def _ket_qua_dat(text, ghi_chu):
    k, g = _khoa(text), _khoa(ghi_chu)
    if 'khongdat' in k or 'chuadat' in k or 'khongdat' in g or 'chuadat' in g:
        return False
    return 'dat' in k or g.startswith('dat') or 'dudieukien' in g


def chuan_hoa_lich(row):
    mon = mon_thi(_lay(row, 'loai_ky_thi', 'loai', 'mon_thi'))
    return {
        'nguon': NGUON, 'mon_thi': mon, 'mon_thi_display': TEN_MON.get(mon, _lay(row, 'loai_ky_thi', 'loai') or ''),
        'dot_thi_ten': _lay(row, 'dot', 'ten_dot', 'dot_thi') or '',
        'sbd': _lay(row, 'sbd', 'so_bao_danh'),
        'ngay_thi': _lay(row, 'ngay_thi'), 'ca_thi': _lay(row, 'ca_thi', 'ca'),
        'phong_thi': _lay(row, 'phong_thi', 'phong'), 'gio_thi': _lay(row, 'thoi_gian_thi', 'gio_thi'),
        'ngay_thi_2': _lay(row, 'ngay_thi_noi', 'ngay_thi_2'), 'ca_thi_2': _lay(row, 'ca_thi_noi', 'ca_thi_2'),
        'phong_thi_2': _lay(row, 'phong_thi_noi', 'phong_thi_2'),
        'bao_luu': _lay(row, 'bao_luu', 'bao_luu_ky_thi'), 'phan_bao_luu': _lay(row, 'phan_bao_luu'),
        'ghi_chu': _lay(row, 'ghi_chu') or '',
        'diem_tong': None, 'xep_loai': None,
    }


def chuan_hoa_ket_qua(row):
    mon = mon_thi(_lay(row, 'loai_ky_thi', 'loai', 'mon_thi'))
    ket_qua = _lay(row, 'ket_qua', 'xep_loai') or ''
    ghi_chu = _lay(row, 'ghi_chu') or ''
    if mon == 'CDR_TIN_HOC':
        d = (_lay(row, 'diem_trac_nghiem', 'trac_nghiem'), _lay(row, 'diem_thuc_hanh', 'thuc_hanh'), None, None)
    else:
        d = (_lay(row, 'nghe'), _lay(row, 'doc'), _lay(row, 'viet'), _lay(row, 'noi'))
    vang = 'vangthi' in _khoa(ghi_chu) or 'vangthi' in _khoa(ket_qua)
    return {
        'nguon': NGUON, 'mon_thi': mon, 'mon_thi_display': TEN_MON.get(mon, _lay(row, 'loai_ky_thi', 'loai') or ''),
        'dot_thi_ten': _lay(row, 'dot', 'ten_dot', 'dot_thi') or '',
        'diem_thanh_phan_1': _so(d[0]), 'diem_thanh_phan_2': _so(d[1]),
        'diem_thanh_phan_3': _so(d[2]), 'diem_thanh_phan_4': _so(d[3]),
        'diem_tong': _so(_lay(row, 'diem_tong', 'tong_diem', 'tong')),
        'chuyen_can': _lay(row, 'chuyen_can'), 'nhom': _lay(row, 'nhom'),
        'xep_loai': 'Vắng thi' if vang else (ket_qua or ghi_chu),
        'ket_qua_text': ket_qua or ghi_chu,
        # chỉ giữ phần nói thêm điều gì ngoài Đạt / Không đạt (ví dụ "Đạt (Bậc 3)", "Đủ điều kiện học tiếng Anh chính khóa")
        'ket_qua_chi_tiet': next((x for x in (ket_qua, ghi_chu)
                                  if x and _khoa(x) not in ('dat', 'khongdat', 'chuadat', 'vangthi')), ''),
        'ket_qua_dat': (not vang) and _ket_qua_dat(ket_qua, ghi_chu),
        'ghi_chu': ghi_chu, 'hieu_luc_den': _lay(row, 'hieu_luc_den', 'co_hieu_luc_den_ngay'),
        'co_ket_qua': True,
    }


def lay_cua_sinh_vien(mssv):
    """{'lich_thi': [...], 'ket_qua': [...]} của một sinh viên, hoặc None khi chưa kết nối / kqt lỗi."""
    mssv = str(mssv or '').strip()
    if not (da_ket_noi() and mssv.isdigit()):
        return None
    key = f'kqt:sv:{mssv}'
    val = cache.get(key)
    if val is not None:
        return val
    url = settings.KQT_API_URL.rstrip('/') + f'/sinh-vien/{mssv}'
    try:
        r = requests.get(url, headers={'X-Api-Key': settings.KQT_API_KEY, 'Accept': 'application/json'},
                         timeout=settings.KQT_TIMEOUT)
    except requests.RequestException as e:
        log.warning('kqt: không gọi được %s (%s)', url, e)
        return None
    if r.status_code == 404:
        val = {'lich_thi': [], 'ket_qua': []}         # kqt chưa có dữ liệu của sinh viên này
    elif r.status_code != 200:
        log.warning('kqt: %s trả về %s', url, r.status_code)
        return None
    else:
        try:
            data = r.json() or {}
        except ValueError:
            log.warning('kqt: %s trả về dữ liệu không phải JSON', url)
            return None
        val = {'lich_thi': [chuan_hoa_lich(x) for x in (data.get('lich_thi') or []) if isinstance(x, dict)],
               'ket_qua': [chuan_hoa_ket_qua(x) for x in (data.get('ket_qua') or []) if isinstance(x, dict)]}
    cache.set(key, val, getattr(settings, 'KQT_CACHE_GIAY', 300))
    return val
