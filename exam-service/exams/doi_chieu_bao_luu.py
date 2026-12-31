"""Đối chiếu đăng ký thi bảo lưu một phần với điểm từng phần đã nhập vào phần mềm (LichSuThi).

Quy định trên form đăng ký: phần muốn bảo lưu phải tham gia thi và đạt kết quả tại đợt đó, tổng điểm đợt đó chưa đạt
CĐR, kết quả không quá 24 tháng kể từ ngày thi. Điểm tối thiểu của phần được bảo lưu do Trung tâm nhập ở cấu hình đợt
(bỏ trống: phần mềm chỉ hiện điểm để cán bộ xem). Đợt cũ chưa nhập vào phần mềm thì báo "chưa có điểm" để kiểm tra tay –
phần mềm không tự từ chối đăng ký.
"""
import re
from datetime import date

from .models import DotThi, LichSuThi, _bo_dau

LA_MA = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10, 'xi': 11, 'xii': 12}
PHAN_1 = {'TN', 'NDV'}                       # Phần 1 (Trắc nghiệm / Nghe + Đọc + Viết); còn lại là Phần 2
DIEM_PHAN = {
    'TN': (('diem_thanh_phan_1', 'Trắc nghiệm'),),
    'TH': (('diem_thanh_phan_2', 'Thực hành'),),
    'NDV': (('diem_thanh_phan_1', 'Nghe'), ('diem_thanh_phan_2', 'Đọc'), ('diem_thanh_phan_3', 'Viết')),
    'NOI': (('diem_thanh_phan_4', 'Nói'),),
}
KET_QUA = {
    'HOP_LE': ('Hợp lệ', 'success'),
    'CO_DIEM': ('Có điểm – cán bộ xem', 'info'),
    'DUOI_NGUONG': ('Phần bảo lưu dưới điểm tối thiểu', 'danger'),
    'VANG': ('Không dự thi phần này', 'danger'),
    'DA_DAT': ('Đợt đó đã đạt CĐR', 'warning'),
    'QUA_HAN': ('Quá 24 tháng', 'danger'),
    'CHUA_CO_DIEM': ('Chưa có điểm đợt đó', 'warning'),
}


def _gon(s):
    return ' '.join(_bo_dau(s).split())


def _so(x):
    return f'{x:g}'


def lui_24_thang(d):
    if not d:
        return None
    try:
        return d.replace(year=d.year - 2)
    except ValueError:                        # 29/02
        return d.replace(year=d.year - 2, day=28)


def ten_ngan(dot):
    return (dot.ten_dot.split('–')[0].split(' - ')[0]).strip()


def phan_tich_ten(ten):
    """'Đợt II+III năm học 2025-2026' -> ([2, 3], '2025-2026'); 'Đợt IV, V, VI năm học …' -> ([4, 5, 6], …)."""
    m = re.search(r'dot\s+(.+?)\s+nam hoc\s+(\d{4})\s*-\s*(\d{4})', _gon(ten))
    if not m:
        return [], ''
    so = []
    for tok in re.split(r'[\s,+&/;]+', m.group(1)):
        if tok.isdigit():
            so.append(int(tok))
        elif tok in LA_MA:
            so.append(LA_MA[tok])
    return so, f'{m.group(2)}-{m.group(3)}'


def tim_dot(ten, loai, truoc=None):
    """Các đợt thi (cùng môn, không tính thi thử, trước đợt đang đăng ký) khớp tên đợt sinh viên khai."""
    g = _gon(ten)
    if not g:
        return []
    qs = DotThi.objects.filter(loai=loai, thi_thu=False)
    if truoc:
        qs = qs.filter(ngay_bat_dau__lt=truoc)
    ds = list(qs.order_by('-ngay_bat_dau', '-id'))
    khop = [d for d in ds if g in (_gon(d.ten_dot), _gon(ten_ngan(d)))]
    if khop:
        return khop
    so, nam = phan_tich_ten(ten)
    if not so:
        return []
    out = []
    for d in ds:
        s2, n2 = (([d.so_dot], d.nam_hoc) if d.so_dot and d.nam_hoc else phan_tich_ten(d.ten_dot))
        if n2 == nam and set(s2) & set(so):
            out.append(d)
    return out


def _kq(ma, chi_tiet):
    nhan, tone = KET_QUA[ma]
    return {'ma': ma, 'nhan': nhan, 'tone': tone, 'chi_tiet': chi_tiet, 'can_kiem_tra': ma != 'HOP_LE'}


def _vang(ls):
    t = _gon(f'{ls.xep_loai or ""} {ls.ghi_chu or ""}')
    return 'vang thi' in t or 'huy ket qua' in t or 'huy kq' in t or 'vpqc' in t


def _danh_gia(dk, cac_dot, ls_theo, co_diem):
    dot = dk.dot
    if not cac_dot:
        return _kq('CHUA_CO_DIEM', f'{dk.dot_bao_luu} chưa có trong phần mềm – kiểm tra kết quả trên file lưu.')
    han = lui_24_thang(dot.ngay_bat_dau)
    con_han = [d for d in cac_dot if not han or not d.ngay_bat_dau or d.ngay_bat_dau >= han]
    if not con_han:
        d = cac_dot[0]
        return _kq('QUA_HAN', f'{ten_ngan(d)} thi ngày {d.ngay_bat_dau:%d/%m/%Y}, quá 24 tháng trước đợt này.')
    ls = None
    for d in con_han:
        x = ls_theo.get((dk.sinh_vien_id, d.id))
        if x is not None and x.mon_thi == d.mon_thi and (x.diem_tong is not None or _vang(x)):
            ls = x
            break
    if ls is None:
        d = con_han[0]
        if not any(x.id in co_diem for x in con_han):
            return _kq('CHUA_CO_DIEM', f'{ten_ngan(d)} chưa nhập điểm vào phần mềm.')
        return _kq('CHUA_CO_DIEM', f'Không có điểm của sinh viên ở {ten_ngan(d)}.')
    d = ls.dot_thi
    if _vang(ls):
        return _kq('VANG', f'{ten_ngan(d)}: {ls.xep_loai or ls.ghi_chu}.')
    if ls.ket_qua_dat:
        return _kq('DA_DAT', f'{ten_ngan(d)} đã đạt (tổng {_so(ls.diem_tong)}) – không cần thi lại.')
    phan = DIEM_PHAN.get(dk.phan_bao_luu, ())
    diem = [(ten, getattr(ls, f)) for f, ten in phan]
    if not diem or any(v is None for _, v in diem):
        return _kq('VANG', f'{ten_ngan(d)}: không có điểm phần được bảo lưu.')
    tong = sum(v for _, v in diem)
    ct = ', '.join(f'{t} {_so(v)}' for t, v in diem) + (f' = {_so(tong)}' if len(diem) > 1 else '')
    nguong = dot.nguong_bao_luu_1 if dk.phan_bao_luu in PHAN_1 else dot.nguong_bao_luu_2
    if nguong is None:
        return _kq('CO_DIEM', f'{ten_ngan(d)}: {ct} (đợt chưa đặt điểm tối thiểu).')
    if tong >= nguong:
        return _kq('HOP_LE', f'{ten_ngan(d)}: {ct} (tối thiểu {_so(nguong)}).')
    return _kq('DUOI_NGUONG', f'{ten_ngan(d)}: {ct}, dưới tối thiểu {_so(nguong)}.')


def doi_chieu_nhieu(dks):
    """{id đăng ký: kết quả đối chiếu} cho các đăng ký bảo lưu (truy vấn gộp, dùng cho danh sách / xuất file)."""
    bl = [d for d in dks if d.hinh_thuc == 'BAO_LUU']
    if not bl:
        return {}
    cache = {}
    for d in bl:
        k = (d.dot.loai, d.dot_bao_luu, d.dot.ngay_bat_dau)
        if k not in cache:
            cache[k] = tim_dot(d.dot_bao_luu, d.dot.loai, d.dot.ngay_bat_dau)
    dot_ids = {x.id for v in cache.values() for x in v}
    sv_ids = {d.sinh_vien_id for d in bl if d.sinh_vien_id}
    ls_theo = {(x.sinh_vien_id, x.dot_thi_id): x for x in
               LichSuThi.objects.filter(dot_thi_id__in=dot_ids, sinh_vien_id__in=sv_ids).select_related('dot_thi')}
    co_diem = set(LichSuThi.objects.filter(dot_thi_id__in=dot_ids, diem_tong__isnull=False)
                  .values_list('dot_thi_id', flat=True).distinct())
    return {d.id: _danh_gia(d, cache[(d.dot.loai, d.dot_bao_luu, d.dot.ngay_bat_dau)], ls_theo, co_diem) for d in bl}


def ket_qua_cu(sinh_vien_id, dot, phan_bao_luu):
    """Kết quả của sinh viên trong 24 tháng trước đợt (cùng môn, đã có điểm) để gợi ý trên form đăng ký bảo lưu."""
    if not sinh_vien_id or not dot.ngay_bat_dau:
        return []
    qs = (LichSuThi.objects.filter(sinh_vien_id=sinh_vien_id, dot_thi__loai=dot.loai, dot_thi__thi_thu=False,
                                   dot_thi__ngay_bat_dau__lt=dot.ngay_bat_dau,
                                   dot_thi__ngay_bat_dau__gte=lui_24_thang(dot.ngay_bat_dau))
          .select_related('dot_thi').order_by('-dot_thi__ngay_bat_dau'))
    out = []
    for ls in qs[:12]:
        if ls.diem_tong is None and not _vang(ls):
            continue
        phan = []
        for ma, ten, _thi in phan_bao_luu:
            v = [getattr(ls, f) for f, _ in DIEM_PHAN.get(ma, ())]
            phan.append({'ten': ten, 'diem': _so(sum(v)) if v and None not in v else '—'})
        out.append({'ten_dot': ten_ngan(ls.dot_thi), 'phan': phan, 'tong': _so(ls.diem_tong) if ls.diem_tong is not None
                    else '', 'dat': ls.ket_qua_dat, 'vang': _vang(ls),
                    'ngay_thi': f'{ls.dot_thi.ngay_bat_dau:%d/%m/%Y}' if isinstance(ls.dot_thi.ngay_bat_dau, date) else ''})
    return out
