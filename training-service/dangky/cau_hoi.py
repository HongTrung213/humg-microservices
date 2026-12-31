"""Câu hỏi bổ sung theo đợt cho form đăng ký (thay các câu hỏi riêng của MS Forms / Google Forms mỗi đợt).

Các trường nghiệp vụ (SĐT, hình thức thi / học, bảo lưu…) vẫn cố định trong phần mềm vì quyết định lệ phí, mã QR.
Phần này chỉ dành cho câu hỏi thay đổi theo đợt: "xin hoãn thi đợt trước", "biết thông tin qua kênh nào", "đã vào nhóm
Zalo lớp chưa"… Cán bộ sửa ở cấu hình đợt; câu trả lời lưu kèm nhãn câu hỏi lúc trả lời nên sửa câu hỏi sau này không
làm hỏng dữ liệu cũ.

Bản sao giống hệt nhau ở exam-service, training-service, certificate-service (scripts/run_tests.sh kiểm tra). Sửa thì
sửa cả ba.
"""
import re
from datetime import date

KIEU = {
    'ngan': 'Trả lời ngắn',
    'doan': 'Đoạn văn',
    'mot': 'Chọn một',
    'nhieu': 'Chọn nhiều',
    'ngay': 'Ngày',
    'so': 'Số',
    'email': 'Email',
}
TOI_DA_CAU = 15
TOI_DA_LUA_CHON = 20
_EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


class CauHoiError(Exception):
    pass


def _gon(v, n):
    return ' '.join(str(v or '').split())[:n]


def chuan_hoa(ds):
    """Kiểm tra danh sách câu hỏi cán bộ nhập. Trả danh sách đã làm sạch, mỗi câu có mã cố định (q1, q2…)."""
    if ds in (None, ''):
        return []
    if not isinstance(ds, list):
        raise CauHoiError('Danh sách câu hỏi không hợp lệ.')
    if len(ds) > TOI_DA_CAU:
        raise CauHoiError(f'Tối đa {TOI_DA_CAU} câu hỏi mỗi đợt – form càng ngắn sinh viên càng điền đủ.')
    out, da_co = [], set()
    so = 0
    for x in ds:
        m = re.match(r'^q(\d+)$', str((x or {}).get('ma') or '')) if isinstance(x, dict) else None
        if m:
            so = max(so, int(m.group(1)))
    for i, x in enumerate(ds, 1):
        if not isinstance(x, dict):
            raise CauHoiError(f'Câu {i} không hợp lệ.')
        nhan = _gon(x.get('nhan'), 300)
        if not nhan:
            raise CauHoiError(f'Câu {i} chưa có nội dung câu hỏi.')
        kieu = x.get('kieu') or 'ngan'
        if kieu not in KIEU:
            raise CauHoiError(f'Câu {i}: kiểu trả lời không hợp lệ.')
        ma = str(x.get('ma') or '')
        if not re.match(r'^q\d+$', ma) or ma in da_co:
            so += 1
            ma = f'q{so}'
        da_co.add(ma)
        lua_chon = []
        if kieu in ('mot', 'nhieu'):
            raw = x.get('lua_chon') or []
            if isinstance(raw, str):
                raw = raw.splitlines()
            lua_chon = list(dict.fromkeys(_gon(c, 150) for c in raw if _gon(c, 150)))
            if len(lua_chon) < 2:
                raise CauHoiError(f'Câu {i} ("{nhan[:40]}"): cần ít nhất 2 lựa chọn.')
            if len(lua_chon) > TOI_DA_LUA_CHON:
                raise CauHoiError(f'Câu {i}: tối đa {TOI_DA_LUA_CHON} lựa chọn.')
        cau = {'ma': ma, 'nhan': nhan, 'kieu': kieu, 'lua_chon': lua_chon, 'bat_buoc': bool(x.get('bat_buoc')),
               'goi_y': _gon(x.get('goi_y'), 300), 'hien_khi': None}
        hk = x.get('hien_khi') or None
        if isinstance(hk, dict) and hk.get('ma') and hk.get('gia_tri'):
            goc = next((c for c in out if c['ma'] == hk['ma'] or c.get('_ma_cu') == hk['ma']), None)
            if not goc or goc['kieu'] != 'mot':
                raise CauHoiError(f'Câu {i}: điều kiện hiện phải dựa vào một câu "Chọn một" đứng trước nó.')
            gt = _gon(hk.get('gia_tri'), 150)
            if gt not in goc['lua_chon']:
                raise CauHoiError(f'Câu {i}: điều kiện hiện dùng lựa chọn "{gt}" không có trong câu "{goc["nhan"][:40]}".')
            cau['hien_khi'] = {'ma': goc['ma'], 'gia_tri': gt}
        cau['_ma_cu'] = str(x.get('ma') or '')
        out.append(cau)
    for c in out:
        c.pop('_ma_cu', None)
    return out


def _dang_hien(cau, gia_tri):
    hk = cau.get('hien_khi')
    return not hk or gia_tri.get(hk['ma']) == hk['gia_tri']


def kiem_tra(ds, du_lieu, bat_buoc=True):
    """Kiểm tra câu trả lời. du_lieu: {mã câu: chuỗi | danh sách}. bat_buoc=False khi cán bộ nhập hộ (được để trống).
    Trả danh sách lưu kèm đăng ký: [{ma, nhan, gia_tri}] – gia_tri là chuỗi, câu chọn nhiều là danh sách."""
    du_lieu = du_lieu if isinstance(du_lieu, dict) else {}
    gia_tri, out = {}, []
    for c in ds or []:
        raw = du_lieu.get(c['ma'])
        if c['kieu'] == 'nhieu':
            ds_chon = raw if isinstance(raw, list) else ([raw] if raw else [])
            v = [x for x in c['lua_chon'] if x in {_gon(y, 150) for y in ds_chon}]
        else:
            v = _gon(raw[0] if isinstance(raw, list) and raw else raw, 2000 if c['kieu'] == 'doan' else 300)
        if not _dang_hien(c, gia_tri):          # câu phụ không áp dụng: bỏ câu trả lời (nếu có)
            continue
        if not v:
            if bat_buoc and c['bat_buoc']:
                raise CauHoiError(f'Vui lòng trả lời: {c["nhan"]}')
            continue
        if c['kieu'] == 'mot' and v not in c['lua_chon']:
            raise CauHoiError(f'Lựa chọn không hợp lệ ở câu: {c["nhan"]}')
        if c['kieu'] == 'ngay':
            try:
                v = date.fromisoformat(v).isoformat()
            except ValueError:
                raise CauHoiError(f'Ngày không hợp lệ ở câu: {c["nhan"]}')
        if c['kieu'] == 'so' and not re.fullmatch(r'-?\d+([.,]\d+)?', v):
            raise CauHoiError(f'Câu "{c["nhan"]}" chỉ nhập số.')
        if c['kieu'] == 'email' and not _EMAIL.match(v):
            raise CauHoiError(f'Email không hợp lệ ở câu: {c["nhan"]}')
        gia_tri[c['ma']] = v
        out.append({'ma': c['ma'], 'nhan': c['nhan'], 'gia_tri': v})
    return out


def chu(tl):
    """Câu trả lời dạng chữ để hiện / xuất Excel."""
    v = (tl or {}).get('gia_tri')
    return '; '.join(v) if isinstance(v, list) else str(v or '')


def cot_xuat(ds, cac_tra_loi):
    """Cột Excel cho câu hỏi: câu hiện tại của đợt trước, rồi câu đã bị xoá nhưng còn câu trả lời cũ.
    Trả (tiêu đề, hàm lấy giá trị theo danh sách trả lời của một đăng ký)."""
    cot = [(c['ma'], c['nhan']) for c in ds or []]
    co = {m for m, _ in cot}
    for tls in cac_tra_loi:
        for t in tls or []:
            if t.get('ma') and t['ma'] not in co:
                co.add(t['ma'])
                cot.append((t['ma'], t.get('nhan') or t['ma']))

    def lay(tls):
        theo_ma = {t.get('ma'): t for t in tls or []}
        return [chu(theo_ma.get(m)) for m, _ in cot]
    return [n for _, n in cot], lay
