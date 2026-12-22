# -*- coding: utf-8 -*-
"""Quản trị dữ liệu tệp lưu trên máy chủ (thư mục _media dùng chung của Gateway và các service).

- Thống kê dung lượng theo nguồn (ảnh đại diện, minh chứng chứng chỉ, tệp yêu cầu hỗ trợ, tệp bài viết…) và
  theo loại tệp; dung lượng ổ đĩa còn trống.
- Đối chiếu với CSDL của từng service (API /he-thong/tep-tham-chieu/) để tìm:
    * tệp "mồ côi": nằm trên đĩa nhưng không còn bản ghi nào trỏ tới (rác sau khi xoá / tải lại);
    * bản ghi mất tệp: CSDL còn trỏ tới tệp đã không còn trên đĩa.
- Chuyển tệp mồ côi vào thùng rác (khôi phục được), xoá vĩnh viễn trong thùng rác.
Chỉ quản trị hệ thống (role admin): thư mục này chứa dữ liệu cá nhân (minh chứng chứng chỉ, ảnh sinh viên).
Nếu một service không trả lời, KHÔNG cho dọn tệp mồ côi (tránh xoá nhầm tệp đang dùng).
"""
import mimetypes
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import urlencode

import requests
from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.db import models
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_POST

from .access import superadmin_required
from .audit import ghi_nhat_ky
from .views import (CERT_SERVICE, CMS_SERVICE, EXAM_SERVICE, NOTIFICATION_SERVICE, STUDENT_SERVICE,
                    _svc_headers)

THUNG_RAC = '.thung_rac'
TUOI_TOI_THIEU = 3600          # tệp mới hơn 1 giờ không coi là mồ côi (có thể đang tải lên dở)
NGUON = [
    ('cms/tep/', 'Tệp đính kèm bài viết / văn bản'),
    ('cms/anh_bia/', 'Ảnh bìa bài viết'),
    ('cms/anh/', 'Ảnh trong nội dung bài viết'),
    ('van_ban/', 'Văn bản quy chế (tệp kiểu cũ)'),
    ('chung_chi/', 'Minh chứng chứng chỉ'),
    ('yeu_cau/', 'Tệp yêu cầu hỗ trợ'),
    ('announcements/', 'Thông báo đợt thi'),
    ('avatars/', 'Ảnh đại diện'),
]
NHOM_LOAI = [
    ('anh', 'Ảnh', {'jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'heic'}),
    ('pdf', 'PDF', {'pdf'}),
    ('word', 'Văn bản (Word…)', {'doc', 'docx', 'odt', 'rtf', 'txt'}),
    ('excel', 'Bảng tính (Excel…)', {'xls', 'xlsx', 'ods', 'csv'}),
    ('ppt', 'Trình chiếu', {'ppt', 'pptx', 'odp'}),
    ('nen', 'Tệp nén', {'zip', 'rar', '7z', 'gz', 'tar'}),
    ('media', 'Âm thanh / video', {'mp3', 'mp4', 'wav', 'm4a', 'webm'}),
]
DICH_VU = [('CMS', CMS_SERVICE), ('Sinh viên', STUDENT_SERVICE), ('Thi', EXAM_SERVICE),
           ('Chứng chỉ', CERT_SERVICE), ('Thông báo / hỗ trợ', NOTIFICATION_SERVICE)]
KICH_THUOC_TRANG = 50


def _root():
    return os.path.realpath(str(settings.MEDIA_ROOT))


def _an_toan(rel, goc=None):
    """Đường dẫn tuyệt đối của rel bên trong goc (mặc định MEDIA_ROOT); sai -> Http404."""
    goc = goc or _root()
    rel = (rel or '').replace('\\', '/').strip('/')
    phan = rel.split('/')
    if not rel or '..' in phan or '' in phan:
        raise Http404
    full = os.path.realpath(os.path.join(goc, *phan))
    if not full.startswith(goc + os.sep):
        raise Http404
    return full


def _nguon(rel):
    return next((nhan for pre, nhan in NGUON if rel.startswith(pre)), 'Khác')


def _nhom(duoi):
    return next(((ma, nhan) for ma, nhan, ds in NHOM_LOAI if duoi in ds), ('khac', 'Khác'))


def _quet(goc, bo_an=True):
    out = []
    if not os.path.isdir(goc):
        return out
    for dp, dns, fns in os.walk(goc):
        if bo_an:
            dns[:] = [d for d in dns if not d.startswith('.')]
        for fn in fns:
            if fn.startswith('.'):
                continue
            full = os.path.join(dp, fn)
            try:
                st = os.stat(full)
            except OSError:
                continue
            rel = os.path.relpath(full, goc).replace(os.sep, '/')
            duoi = os.path.splitext(fn)[1].lower().lstrip('.')
            ma, nhan = _nhom(duoi)
            out.append({'path': rel, 'ten': fn, 'kich_thuoc': st.st_size, 'mtime': st.st_mtime,
                        'ngay': datetime.fromtimestamp(st.st_mtime), 'duoi': duoi, 'nhom': ma, 'nhom_label': nhan,
                        'nguon': _nguon(rel)})
    return out


def _tham_chieu_gateway():
    out = []
    for model in apps.get_models():
        if model._meta.app_label in ('admin', 'auth', 'contenttypes', 'sessions') or model._meta.proxy:
            continue
        for f in model._meta.get_fields():
            if isinstance(f, models.FileField):
                qs = model._default_manager.exclude(**{f.name: ''}).exclude(**{f'{f.name}__isnull': True})
                nguon = f'gateway.{model.__name__}.{f.name}'
                out += [{'path': p, 'nguon': nguon} for p in qs.values_list(f.name, flat=True)]
    return out


def _tham_chieu():
    """{path: nguồn} gộp từ Gateway + các service, và danh sách service không trả lời."""
    refs, loi = {}, []
    for r in _tham_chieu_gateway():
        refs[r['path']] = r['nguon']

    def _goi(item):
        ten, base = item
        try:
            resp = requests.get(base + 'he-thong/tep-tham-chieu/', headers=_svc_headers(), timeout=20)
            if resp.status_code == 200:
                return ten, resp.json().get('tep', []), None
            return ten, [], f'{ten}: HTTP {resp.status_code}'
        except (requests.RequestException, ValueError) as e:
            return ten, [], f'{ten}: {e.__class__.__name__}'

    with ThreadPoolExecutor(max_workers=len(DICH_VU)) as ex:
        for ten, ds, err in ex.map(_goi, DICH_VU):
            if err:
                loi.append(err)
            for r in ds:
                refs[r.get('path')] = f"{ten} · {r.get('nguon', '')}"
    return refs, loi


def _thung_rac():
    goc = os.path.join(_root(), THUNG_RAC)
    ds = _quet(goc, bo_an=False)
    for t in ds:
        lo, _, goc_rel = t['path'].partition('/')
        t['lo'], t['goc'] = lo, goc_rel
        t['nguon'] = _nguon(goc_rel)
    ds.sort(key=lambda t: t['mtime'], reverse=True)
    return ds


def _ty_le(rows, khoa='kich_thuoc'):
    lon = max([r[khoa] for r in rows] + [1])
    for r in rows:
        r['ti_le'] = round(r[khoa] * 100 / lon)
    return rows


@superadmin_required
def quan_tri_tep(request):
    root = _root()
    files = _quet(root)
    refs, loi_dv = _tham_chieu()
    du_lieu_day_du = not loi_dv
    now = time.time()
    tren_dia = set()
    for f in files:
        tren_dia.add(f['path'])
        f['dung_boi'] = refs.get(f['path'], '')
        f['mo_coi'] = du_lieu_day_du and not f['dung_boi'] and now - f['mtime'] > TUOI_TOI_THIEU
    mat_tep = sorted([(p, n) for p, n in refs.items() if p and p not in tren_dia])

    tong = sum(f['kich_thuoc'] for f in files)
    mo_coi = [f for f in files if f['mo_coi']]
    try:
        o_dia = shutil.disk_usage(root if os.path.isdir(root) else os.path.dirname(root))
    except OSError:
        o_dia = None

    theo_nguon = {}
    for f in files:
        r = theo_nguon.setdefault(f['nguon'], {'ten': f['nguon'], 'so': 0, 'kich_thuoc': 0, 'mo_coi': 0})
        r['so'] += 1
        r['kich_thuoc'] += f['kich_thuoc']
        r['mo_coi'] += 1 if f['mo_coi'] else 0
    theo_loai = {}
    for f in files:
        r = theo_loai.setdefault(f['nhom'], {'ma': f['nhom'], 'ten': f['nhom_label'], 'so': 0, 'kich_thuoc': 0})
        r['so'] += 1
        r['kich_thuoc'] += f['kich_thuoc']

    # --- danh sách có lọc ---
    G = request.GET
    nguon, nhom, tt, q = G.get('nguon') or '', G.get('nhom') or '', G.get('tt') or '', (G.get('q') or '').strip().lower()
    sx = G.get('sx') if G.get('sx') in ('lon', 'moi', 'cu', 'ten') else 'lon'
    ds = files
    if nguon:
        ds = [f for f in ds if f['nguon'] == nguon]
    if nhom:
        ds = [f for f in ds if f['nhom'] == nhom]
    if tt == 'mo_coi':
        ds = [f for f in ds if f['mo_coi']]
    elif tt == 'dang_dung':
        ds = [f for f in ds if f['dung_boi']]
    if q:
        ds = [f for f in ds if q in f['path'].lower()]
    khoa = {'lon': (lambda f: -f['kich_thuoc']), 'moi': (lambda f: -f['mtime']), 'cu': (lambda f: f['mtime']),
            'ten': (lambda f: f['path'].lower())}[sx]
    ds = sorted(ds, key=khoa)
    try:
        page = max(1, int(G.get('page') or 1))
    except ValueError:
        page = 1
    so_trang = max(1, -(-len(ds) // KICH_THUOC_TRANG))
    page = min(page, so_trang)
    trang = ds[(page - 1) * KICH_THUOC_TRANG: page * KICH_THUOC_TRANG]
    qs = urlencode({k: v for k, v in (('nguon', nguon), ('nhom', nhom), ('tt', tt), ('q', q), ('sx', sx)) if v})

    rac = _thung_rac()
    return render(request, 'admin/system/quan_tri_tep.html', {
        'root': root, 'tong': tong, 'so_tep': len(files), 'o_dia': o_dia,
        'o_dia_pct': round(o_dia.used * 100 / o_dia.total) if o_dia and o_dia.total else None,
        'mo_coi_so': len(mo_coi), 'mo_coi_kt': sum(f['kich_thuoc'] for f in mo_coi),
        'mat_tep': mat_tep[:100], 'mat_tep_so': len(mat_tep),
        'loi_dv': loi_dv, 'du_lieu_day_du': du_lieu_day_du,
        'theo_nguon': _ty_le(sorted(theo_nguon.values(), key=lambda r: -r['kich_thuoc'])),
        'theo_loai': _ty_le(sorted(theo_loai.values(), key=lambda r: -r['kich_thuoc'])),
        'lon_nhat': sorted(files, key=lambda f: -f['kich_thuoc'])[:10],
        'files': trang, 'so_ket_qua': len(ds), 'page': page, 'so_trang': so_trang,
        'cac_trang': list(range(max(1, page - 2), min(so_trang, page + 2) + 1)), 'qs': qs,
        'nguon': nguon, 'nhom': nhom, 'tt': tt, 'q': G.get('q') or '', 'sx': sx,
        'nguon_choices': [n for _, n in NGUON] + ['Khác'], 'nhom_choices': [(m, n) for m, n, _ in NHOM_LOAI] + [('khac', 'Khác')],
        'rac': rac[:200], 'rac_so': len(rac), 'rac_kt': sum(t['kich_thuoc'] for t in rac),
        'tuoi_gio': TUOI_TOI_THIEU // 3600,
    })


@superadmin_required
def quan_tri_tep_tai(request):
    """Tải / xem một tệp. Chỉ ảnh và PDF được hiển thị trực tiếp, còn lại luôn tải về."""
    rel = request.GET.get('p') or ''
    goc = os.path.join(_root(), THUNG_RAC) if request.GET.get('rac') == '1' else None
    full = _an_toan(rel, os.path.realpath(goc) if goc else None)
    if not os.path.isfile(full):
        raise Http404
    ctype = mimetypes.guess_type(full)[0] or 'application/octet-stream'
    inline = request.GET.get('xem') == '1' and ctype in ('image/jpeg', 'image/png', 'image/webp', 'image/gif',
                                                         'application/pdf')
    resp = FileResponse(open(full, 'rb'), content_type=ctype if inline else 'application/octet-stream')
    resp['Content-Disposition'] = content_disposition_header(not inline, os.path.basename(full))
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Cache-Control'] = 'private, no-store'
    return resp


def _quay_lai(request):
    return redirect(reverse('quan_tri_tep') + ('?' + request.POST.get('qs', '') if request.POST.get('qs') else ''))


@superadmin_required
@require_POST
def quan_tri_tep_don(request):
    """Chuyển tệp mồ côi vào thùng rác. Kiểm tra lại trạng thái mồ côi tại thời điểm bấm."""
    refs, loi_dv = _tham_chieu()
    if loi_dv:
        messages.error(request, 'Không dọn được: chưa lấy đủ dữ liệu từ các service (' + '; '.join(loi_dv)
                       + '). Kiểm tra các service đang chạy rồi thử lại.')
        return _quay_lai(request)
    root = _root()
    if request.POST.get('tat_ca') == '1':
        chon = [f['path'] for f in _quet(root)]
    else:
        chon = request.POST.getlist('p')
    lo = datetime.now().strftime('%Y%m%d-%H%M%S')
    now = time.time()
    da_chuyen, bo_qua, dung_luong = 0, 0, 0
    for rel in chon:
        try:
            full = _an_toan(rel, root)
        except Http404:
            bo_qua += 1
            continue
        rel = os.path.relpath(full, root).replace(os.sep, '/')
        if rel.startswith(THUNG_RAC + '/') or rel in refs or not os.path.isfile(full) \
                or now - os.path.getmtime(full) <= TUOI_TOI_THIEU:
            bo_qua += 1
            continue
        dich = os.path.join(root, THUNG_RAC, lo, *rel.split('/'))
        os.makedirs(os.path.dirname(dich), exist_ok=True)
        dung_luong += os.path.getsize(full)
        shutil.move(full, dich)
        da_chuyen += 1
    _xoa_thu_muc_rong(root)
    ghi_nhat_ky(request, 'delete', f'Chuyển {da_chuyen} tệp mồ côi ({dung_luong} byte) vào thùng rác {lo}; bỏ qua {bo_qua}',
                doi_tuong='quan_tri_tep')
    if da_chuyen:
        messages.success(request, f'Đã chuyển {da_chuyen} tệp mồ côi vào thùng rác '
                                  f'({dung_luong / 1048576:.1f} MB). Có thể khôi phục trong mục Thùng rác.')
    if bo_qua:
        messages.warning(request, f'Bỏ qua {bo_qua} tệp vì đang được sử dụng, mới tải lên hoặc không còn tồn tại.')
    if not da_chuyen and not bo_qua:
        messages.info(request, 'Chưa chọn tệp nào.')
    return _quay_lai(request)


def _xoa_thu_muc_rong(root):
    for dp, dns, fns in os.walk(root, topdown=False):
        if dp == root or os.path.basename(dp) == THUNG_RAC:
            continue
        try:
            if not os.listdir(dp):
                os.rmdir(dp)
        except OSError:
            pass


@superadmin_required
@require_POST
def quan_tri_thung_rac(request):
    """hanh_dong = khoi_phuc | xoa (các tệp chọn) | don_sach (toàn bộ thùng rác)."""
    root = _root()
    rac_goc = os.path.realpath(os.path.join(root, THUNG_RAC))
    hanh_dong = request.POST.get('hanh_dong')
    if hanh_dong == 'don_sach':
        ds = _thung_rac()
        if os.path.isdir(rac_goc):
            shutil.rmtree(rac_goc, ignore_errors=True)
        ghi_nhat_ky(request, 'delete', f'Xoá vĩnh viễn thùng rác: {len(ds)} tệp', doi_tuong='quan_tri_tep')
        messages.success(request, f'Đã xoá vĩnh viễn {len(ds)} tệp trong thùng rác.')
        return redirect(reverse('quan_tri_tep') + '#thung-rac')
    ok, loi = 0, 0
    for rel in request.POST.getlist('p'):
        try:
            full = _an_toan(rel, rac_goc)
        except Http404:
            loi += 1
            continue
        if not os.path.isfile(full):
            loi += 1
            continue
        if hanh_dong == 'khoi_phuc':
            goc_rel = rel.replace('\\', '/').split('/', 1)[1] if '/' in rel else ''
            if not goc_rel:
                loi += 1
                continue
            dich = _an_toan(goc_rel, root)
            if os.path.exists(dich):
                loi += 1
                continue
            os.makedirs(os.path.dirname(dich), exist_ok=True)
            shutil.move(full, dich)
            ok += 1
        elif hanh_dong == 'xoa':
            os.remove(full)
            ok += 1
    _xoa_thu_muc_rong(rac_goc) if os.path.isdir(rac_goc) else None
    ghi_nhat_ky(request, 'delete' if hanh_dong == 'xoa' else 'update',
                f'Thùng rác – {hanh_dong}: {ok} tệp, lỗi {loi}', doi_tuong='quan_tri_tep')
    if ok:
        messages.success(request, f'Đã {"khôi phục" if hanh_dong == "khoi_phuc" else "xoá vĩnh viễn"} {ok} tệp.')
    if loi:
        messages.warning(request, f'{loi} tệp không xử lý được (đã tồn tại tệp cùng tên ở vị trí gốc, hoặc không còn).')
    return redirect(reverse('quan_tri_tep') + '#thung-rac')
