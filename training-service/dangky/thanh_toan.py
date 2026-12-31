"""Mã VietQR và đọc file sao kê cho học phí lớp bồi dưỡng / TATCPlus (tài khoản của Trung tâm).

Bản rút gọn từ exam-service/exams/dangkythi.py (lệ phí thi CĐR, tài khoản của Nhà trường). Các service chạy riêng nên
mỗi bên giữ một bản: sửa cách tạo mã QR hoặc cách đọc sao kê thì sửa cả hai nơi.
"""
import hashlib
import numbers
import re
import unicodedata

NGAN_HANG = {'970418': 'BIDV', '970436': 'Vietcombank', '970415': 'VietinBank', '970405': 'Agribank',
             '970407': 'Techcombank', '970422': 'MB', '970416': 'ACB', '970432': 'VPBank', '970403': 'Sacombank',
             '970423': 'TPBank'}
MAX_FILE_MB = 10
_PHAN_CACH = r'[ .\-_]*'


class ThanhToanError(Exception):
    pass


def chuoi(v, n):
    return ' '.join(str(v or '').split())[:n]


def tien(n):
    return f'{n:,}'.replace(',', '.') + ' đồng' if n else ''


def khong_dau(v):
    """Chữ thường, bỏ dấu, gộp khoảng trắng – dùng để so khớp."""
    s = unicodedata.normalize('NFD', str(v or '').lower().replace('đ', 'd'))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).split())


def ascii_ten(v):
    """Bỏ dấu, chỉ giữ chữ, số, dấu cách (app ngân hàng không nhận ký tự đặc biệt trong nội dung)."""
    s = unicodedata.normalize('NFD', str(v or '').replace('Đ', 'D').replace('đ', 'd'))
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return ' '.join(re.sub(r'[^0-9A-Za-z ]', ' ', s).split())


# ------------------------------------------------------------------ mã VietQR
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


# ------------------------------------------------------------------ cú pháp nội dung chuyển khoản
def dien_mau(mau, gia_tri):
    """Điền cú pháp, vd "{MSSV} {HOTENLIEN} {SDT} TATCPlus {KHOA}". Giá trị trống thì bỏ luôn dấu phân cách đi kèm."""
    out, cho = '', ''
    for phan in re.split(r'(\{[A-Z]+\})', mau or ''):
        m = re.fullmatch(r'\{([A-Z]+)\}', phan)
        if not m:
            if cho and re.fullmatch(_PHAN_CACH, cho) and re.fullmatch(_PHAN_CACH, phan):
                continue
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


def kiem_mau(mau, tu_mau, mac_dinh):
    mau = ' '.join(str(mau or '').split())
    if not mau:
        return mac_dinh
    if len(mau) > 100:
        raise ThanhToanError('Cú pháp nội dung chuyển khoản quá dài.')
    sai = [t for t in re.findall(r'\{([^}]*)\}', mau) if t not in tu_mau]
    if sai:
        raise ThanhToanError('Cú pháp chỉ dùng được: ' + ', '.join('{' + k + '}' for k in tu_mau) + '.')
    if '{MSSV}' not in mau:
        raise ThanhToanError('Cú pháp phải có {MSSV} để phần mềm đối chiếu được sao kê.')
    if re.search(r'[^0-9A-Za-z .\-_]', re.sub(r'\{[A-Z]+\}', '', mau)):
        raise ThanhToanError('Ngoài các mục {…}, cú pháp chỉ dùng chữ không dấu, số, dấu chấm, gạch ngang, dấu cách.')
    return mau


def tu_co_dinh(mau):
    """Chữ cố định trong cú pháp (vd "TATCPlus", "cdrTA02", "CNTTplus01") – dùng để nhận ra giao dịch của loại lớp nào."""
    return [w.upper() for w in re.findall(r'[A-Za-z][A-Za-z0-9]{2,}', re.sub(r'\{[A-Z]+\}', ' ', mau or ''))]


# ------------------------------------------------------------------ đọc file sao kê
TU_KHOA = {
    'noi_dung': ('noi dung', 'dien giai', 'mo ta', 'chi tiet', 'description', 'details', 'remark', 'narrative'),
    'so_tien': ('ghi co', 'credit', 'tien vao', 'phat sinh co', 'so tien co', 'so tien', 'amount'),
    'ma': ('so tham chieu', 'ma giao dich', 'so giao dich', 'so but toan', 'ma gd', 'so gd', 'reference', 'ref', 'so ct'),
    'thoi_gian': ('ngay giao dich', 'ngay gd', 'thoi gian', 'ngay hach toan', 'ngay', 'date'),
}


def so_tien(v):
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


def ma_gd(ma, thoi_gian, tien_vao, noi_dung):
    ma = chuoi(ma, 60)
    if ma:
        return ma
    return 'SK-' + hashlib.sha1(f'{thoi_gian}|{tien_vao}|{noi_dung}'.encode()).hexdigest()[:16]


def _tien_mau(v):
    """Giá trị trông như số tiền: kiểu số, hoặc chữ dạng 1.635.300 / 1,635,300 (VND). SĐT dạng chữ không tính."""
    if isinstance(v, numbers.Number) and not isinstance(v, bool):
        return float(v) if v == v else None
    if isinstance(v, str) and re.fullmatch(r'\d{1,3}([.,]\d{3})+([.,]\d{1,2})?\s*(vnd|vnđ|đ)?', v.strip(), re.I):
        return float(so_tien(v))
    return None


def _doan_cot(rows):
    """Đoán cột cho file sao kê không có tiêu đề: số tiền = cột số lặp lại nhiều nhất, nội dung = cột chữ dài nhất,
    mã giao dịch = cột chữ-số không trùng, ngày = cột kiểu ngày."""
    mau = [r for r in rows if any(x not in (None, '') for x in r)][:300]
    if not mau:
        return {}
    so_cot = max(len(r) for r in mau)
    cot, diem_tien, dai, duy_nhat, ngay = {}, {}, {}, {}, {}
    for j in range(so_cot):
        vals = [r[j] for r in mau if j < len(r) and r[j] not in (None, '')]
        if len(vals) < len(mau) * 0.6:
            continue
        so = [x for x in (_tien_mau(v) for v in vals) if x is not None and 1000 <= x < 1e9]
        if len(so) >= len(vals) * 0.6:
            diem_tien[j] = max(so.count(x) for x in set(so))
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


def doc_sao_ke(f):
    """Đọc file sao kê (.xlsx / .xls / .csv) -> (danh sách giao dịch ghi có, mô tả cột đã nhận). Chỉ giữ tiền vào."""
    from openpyxl.utils import get_column_letter
    ten = (getattr(f, 'name', '') or '').lower()
    if not ten.endswith(('.xlsx', '.xls', '.csv')):
        raise ThanhToanError('File sao kê phải là .xlsx, .xls hoặc .csv.')
    if getattr(f, 'size', 0) > MAX_FILE_MB * 1024 * 1024:
        raise ThanhToanError(f'File vượt quá {MAX_FILE_MB} MB.')
    try:
        import pandas as pd
        if ten.endswith('.csv'):
            df = pd.read_csv(f, header=None, dtype=object, encoding='utf-8-sig', on_bad_lines='skip')
        else:
            df = pd.read_excel(f, header=None, dtype=object)
    except Exception:
        raise ThanhToanError('Không đọc được file sao kê.')
    rows = df.where(df.notna(), None).values.tolist()
    cot, header = {}, None
    for i, r in enumerate(rows[:40]):
        keys = [khong_dau(x) for x in r]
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
    if not co_tieu_de:
        cot, header = _doan_cot(rows), -1
        if 'noi_dung' not in cot or 'so_tien' not in cot:
            raise ThanhToanError('Không nhận ra cột "Nội dung / Diễn giải" và "Số tiền ghi có" trong file sao kê.')
    out = []
    for r in rows[header + 1:]:
        def o(k):
            j = cot.get(k)
            return r[j] if j is not None and j < len(r) else None
        t = so_tien(o('so_tien'))
        nd = str(o('noi_dung') or '').strip()
        if t <= 0 or not nd:
            continue
        tg = str(o('thoi_gian') or '').strip()[:40]
        out.append({'ma_giao_dich': ma_gd(o('ma'), tg, t, nd), 'so_tien': t, 'noi_dung': nd[:300], 'thoi_gian': tg})
    ten_cot = {'noi_dung': 'Nội dung', 'so_tien': 'Số tiền', 'ma': 'Mã giao dịch', 'thoi_gian': 'Ngày'}
    mo_ta = ('Theo dòng tiêu đề: ' if co_tieu_de else 'File không có tiêu đề, phần mềm tự nhận diện: ') + ', '.join(
        f'{ten_cot[k]} = cột {get_column_letter(v + 1)}' for k, v in cot.items())
    return out, mo_ta
