# -*- coding: utf-8 -*-
"""CMS trên Gateway.

Quản trị: dashboard thống kê (bài viết, lượt xem, lượt chia sẻ, lượt tải), danh sách bài có lọc,
soạn bài (người đăng, ảnh bìa tải lên, hẹn giờ, ghim, nhiều tệp đính kèm), ảnh chèn trong trình soạn
thảo, văn bản quy chế.
Cổng thông tin: danh sách / tìm kiếm / phân trang, chi tiết bài (người đăng, lượt xem, chia sẻ, tệp đính
kèm, xem nội dung PDF ngay trong bài), văn bản quy chế, và phục vụ /media/ an toàn.
"""
import mimetypes
import os
from math import ceil
from urllib.parse import quote, unquote, urlencode

import requests
from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404, JsonResponse, StreamingHttpResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_POST

from .access import CAN_BO, admin_required, vai_tro
from .security import url_an_toan
from .views import CMS_SERVICE, _auth_headers, _svc_headers, call_api

LOAI_VAN_BAN = [('QUY_CHE', 'Quy chế'), ('BIEU_MAU', 'Biểu mẫu'), ('HUONG_DAN', 'Hướng dẫn'), ('VAN_BAN', 'Văn bản khác')]
TRANG_THAI = {'DA_DANG': ('Đã đăng', 'success'), 'NHAP': ('Bản nháp', 'secondary'), 'HEN_GIO': ('Hẹn giờ', 'warning')}
SAP_XEP_ADMIN = [('moi_nhat_thuan', 'Mới đăng'), ('cap_nhat', 'Mới cập nhật'), ('xem_nhieu', 'Xem nhiều'),
                 ('chia_se_nhieu', 'Chia sẻ nhiều'), ('cu_nhat', 'Cũ nhất'), ('tieu_de', 'Tiêu đề A–Z')]
INLINE_CMS = ('application/pdf', 'image/jpeg', 'image/png', 'image/webp', 'image/gif')
DON_VI_MAC_DINH = settings.TEN_TRUNG_TAM
BOT = ('bot', 'crawl', 'spider', 'slurp', 'facebookexternalhit', 'zalo', 'preview', 'curl', 'python-requests', 'wget')
MAX_TEP_GATEWAY = 20


# ----------------------------------------------------------------------------------------------------------
# Tiện ích
# ----------------------------------------------------------------------------------------------------------
def _json(resp, mac_dinh=None):
    try:
        return resp.json() if resp is not None and resp.status_code < 500 else mac_dinh
    except ValueError:
        return mac_dinh


def _ds(resp):
    data = _json(resp, []) if resp is not None and resp.status_code == 200 else []
    if isinstance(data, dict):
        data = data.get('results', [])
    return data if isinstance(data, list) else []


def _loi_api(resp, mac_dinh='Không lưu được, vui lòng thử lại.'):
    """Gom thông báo lỗi của DRF ({'slug': ['…'], 'file': ['…', '…']}) thành một chuỗi dễ đọc."""
    if resp is None:
        return 'Không kết nối được dịch vụ CMS.'
    data = _json(resp)
    if isinstance(data, list) and data:
        return '; '.join(str(x) for x in data)
    if not isinstance(data, dict):
        return mac_dinh
    TEN = {'tieu_de': 'Tiêu đề', 'slug': 'Đường dẫn', 'anh_bia': 'Ảnh bìa', 'file': 'Tệp', 'hinh_anh': 'Ảnh (URL)',
           'ngay_dang': 'Ngày đăng', 'noi_dung': 'Nội dung', 'file_dinh_kem': 'Tệp', 'category_id': 'Danh mục'}
    phan = []
    for k, v in data.items():
        v = v if isinstance(v, list) else [v]
        nhan = '' if k in ('detail', 'non_field_errors') else f"{TEN.get(k, k)}: "
        phan.append(nhan + '; '.join(str(x) for x in v))
    return ' | '.join(phan) or mac_dinh


def _ten_hien_thi(user):
    return (user.get_full_name() or '').strip() or user.username


def _la_can_bo(request):
    return vai_tro(getattr(request, 'user', None)) in CAN_BO


def _gan_trang_thai(posts):
    for p in posts:
        nhan, tone = TRANG_THAI.get(p.get('trang_thai') or 'DA_DANG', TRANG_THAI['DA_DANG'])
        p['trang_thai_label'], p['trang_thai_tone'] = nhan, tone
    return posts


def _la_bot(request):
    ua = (request.META.get('HTTP_USER_AGENT') or '').lower()
    return not ua or any(b in ua for b in BOT)


def _danh_dau_phien(request, khoa, gia_tri, toi_da=300):
    """True nếu lần đầu trong phiên (dùng để đếm lượt xem / chia sẻ / tải không trùng)."""
    ds = request.session.get(khoa) or []
    if gia_tri in ds:
        return False
    ds.append(gia_tri)
    request.session[khoa] = ds[-toi_da:]
    return True


def _chuyen_tiep_tep(url, headers, inline=False, params=None):
    """Stream tệp từ CMS về trình duyệt. Chỉ PDF / ảnh được hiển thị trực tiếp; còn lại buộc tải về."""
    try:
        r = requests.get(url, headers=headers, params=params, stream=True, timeout=60)
    except requests.RequestException:
        raise Http404('Không kết nối được dịch vụ CMS')
    if r.status_code != 200:
        r.close()
        raise Http404('Không tìm thấy tệp')
    ctype = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
    ten = unquote(r.headers.get('X-Ten-Tep') or '') or 'tep'
    inline = inline and ctype in INLINE_CMS
    out = StreamingHttpResponse(r.iter_content(64 * 1024), content_type=ctype if inline else 'application/octet-stream')
    if r.headers.get('Content-Length'):
        out['Content-Length'] = r.headers['Content-Length']
    out['Content-Disposition'] = content_disposition_header(not inline, ten)
    out['X-Content-Type-Options'] = 'nosniff'
    out['Cache-Control'] = 'private, max-age=300'
    return out


def _tep_tu_form(request, ten='tep_moi'):
    return [('file', (f.name, f, f.content_type or 'application/octet-stream')) for f in request.FILES.getlist(ten)]


def _tai_tep_len(request, loai, obj_id):
    """Gửi các tệp chọn ở form lên CMS. Trả về (số tệp đã lưu, thông báo lỗi hoặc '')."""
    files = _tep_tu_form(request)
    if not files:
        return 0, ''
    if len(files) > MAX_TEP_GATEWAY:
        return 0, f'Chọn tối đa {MAX_TEP_GATEWAY} tệp mỗi lần.'
    resp = call_api(request, 'POST', CMS_SERVICE + 'tep/', data={loai: obj_id}, files=files)
    if resp is not None and resp.status_code == 201:
        return len(_json(resp, [])), ''
    return 0, _loi_api(resp, 'Tải tệp đính kèm thất bại.')


def _phan_trang(page, tong, kich_thuoc):
    so_trang = max(1, ceil((tong or 0) / kich_thuoc))
    page = min(max(page, 1), so_trang)
    tu, den = max(1, page - 2), min(so_trang, page + 2)
    return {'page': page, 'so_trang': so_trang, 'tong': tong, 'cac_trang': list(range(tu, den + 1)),
            'co_truoc': page > 1, 'co_sau': page < so_trang}


def _so_trang(request):
    try:
        return max(1, int(request.GET.get('page') or 1))
    except ValueError:
        return 1


def _tuyet_doi(request, url):
    return request.build_absolute_uri(url) if url and url.startswith('/') else (url or '')


def _danh_muc(request=None, headers=None):
    try:
        r = requests.get(CMS_SERVICE + 'danhmuc/', headers=headers or _svc_headers(), timeout=5)
        return _ds(r)
    except requests.RequestException:
        return []


# ----------------------------------------------------------------------------------------------------------
# QUẢN TRỊ: dashboard
# ----------------------------------------------------------------------------------------------------------
KY_THONG_KE = [('7n', '7 ngày'), ('14n', '14 ngày'), ('1t', '1 tháng'), ('1q', '1 quý'), ('6t', '6 tháng'), ('1nam', '1 năm')]
NHOM_THONG_KE = [('', 'Tự động'), ('ngay', 'Theo ngày'), ('tuan', 'Theo tuần'), ('thang', 'Theo tháng')]
TEN_NHOM = {'ngay': 'ngày', 'tuan': 'tuần', 'thang': 'tháng'}


@admin_required
def cms_dashboard(request):
    """?ky=7n|14n|1t|1q|6t|1nam hoặc ?tu_ngay=&den_ngay= (tùy chọn); ?nhom=ngay|tuan|thang."""
    params = {k: request.GET.get(k) for k in ('ky', 'tu_ngay', 'den_ngay', 'nhom', 'ngay') if request.GET.get(k)}
    resp = call_api(request, 'GET', CMS_SERVICE + 'thong-ke/', params=params)
    if resp is not None and resp.status_code == 400:
        loi = _json(resp, {})
        messages.error(request, ' '.join(v if isinstance(v, str) else ' '.join(v) for v in loi.values())
                       if isinstance(loi, dict) and loi else 'Khoảng thời gian không hợp lệ.')
        params = {k: v for k, v in params.items() if k == 'nhom'}
        resp = call_api(request, 'GET', CMS_SERVICE + 'thong-ke/', params=params)
    tk = _json(resp, {}) if resp is not None and resp.status_code == 200 else {}
    if not tk:
        messages.error(request, 'Không lấy được số liệu từ dịch vụ CMS.')

    def _pct(moi, cu):
        if not cu:
            return None
        return round((moi - cu) * 100 / cu)

    ky, ky_truoc = tk.get('ky') or {}, tk.get('ky_truoc') or {}
    bien_dong = {k: _pct(ky.get(k, 0), ky_truoc.get(k, 0)) for k in ('xem', 'chia_se', 'tai')}
    for nhom in ('theo_danh_muc', 'theo_nguoi_dang'):
        rows = tk.get(nhom) or []
        lon_nhat = max([r.get('xem_ky', r.get('xem')) or 0 for r in rows] + [1])
        for r in rows:
            r.setdefault('xem_ky', r.get('xem') or 0)
            r['ti_le'] = round((r.get('xem_ky') or 0) * 100 / lon_nhat)
    kenh = tk.get('theo_kenh_chia_se') or []
    tong_kenh = sum(r['so'] for r in kenh) or 1
    for r in kenh:
        r['ti_le'] = round(r['so'] * 100 / tong_kenh)
    for k in ('top_xem', 'top_chia_se', 'bai_moi'):
        _gan_trang_thai(tk.get(k) or [])
    chuoi = tk.get('chuoi') or [{'nhan': d['ngay'][8:10] + '/' + d['ngay'][5:7], 'tu': d['ngay'], 'den': d['ngay'],
                                 'xem': d.get('xem', 0), 'chia_se': d.get('chia_se', 0), 'tai': d.get('tai', 0)}
                                for d in tk.get('theo_ngay') or []]
    nhom = tk.get('nhom') or 'ngay'
    return render(request, 'admin/cms/dashboard.html', {
        'tk': tk, 'tong': tk.get('tong') or {}, 'ky': ky, 'bien_dong': bien_dong,
        'ky_thong_ke': KY_THONG_KE, 'nhom_thong_ke': NHOM_THONG_KE,
        'ky_ma': tk.get('ky_ma') or ('tuy_chon' if request.GET.get('tu_ngay') else request.GET.get('ky') or '1t'),
        'nhom_chon': request.GET.get('nhom', ''), 'nhom': nhom, 'ten_nhom': TEN_NHOM.get(nhom, 'ngày'),
        'chuoi': chuoi, 'theo_ngay': tk.get('theo_ngay') or [],
        'hom_nay': timezone.localdate().isoformat(),
    })


# ----------------------------------------------------------------------------------------------------------
# QUẢN TRỊ: bài viết
# ----------------------------------------------------------------------------------------------------------
@admin_required
def post_list(request):
    G = request.GET
    q, cat, tt, nd = (G.get('q') or '').strip(), G.get('category') or '', G.get('trang_thai') or '', G.get('nguoi_dang') or ''
    ordering = G.get('ordering') or 'moi_nhat_thuan'
    page, kich_thuoc = _so_trang(request), 20
    params = {'gon': 1, 'page': page, 'page_size': kich_thuoc, 'ordering': ordering}
    for k, v in (('search', q), ('category', cat), ('trang_thai', tt), ('nguoi_dang', nd)):
        if v:
            params[k] = v
    resp = call_api(request, 'GET', CMS_SERVICE + 'baiviet/', params=params)
    if resp is not None and resp.status_code == 404 and page > 1:      # trang vượt quá -> về trang 1
        params['page'] = page = 1
        resp = call_api(request, 'GET', CMS_SERVICE + 'baiviet/', params=params)
    data = _json(resp, {}) if resp is not None and resp.status_code == 200 else {}
    posts = _gan_trang_thai(data.get('results', []) if isinstance(data, dict) else [])
    dem = {}
    tk = call_api(request, 'GET', CMS_SERVICE + 'thong-ke/', params={'ngay': 7})
    tong = (_json(tk, {}) or {}).get('tong', {}) if tk is not None and tk.status_code == 200 else {}
    dem = {'tat_ca': tong.get('so_bai', 0), 'DA_DANG': tong.get('da_dang', 0), 'NHAP': tong.get('nhap', 0),
           'HEN_GIO': tong.get('hen_gio', 0)}
    nguoi = _ds(call_api(request, 'GET', CMS_SERVICE + 'baiviet/nguoi-dang/'))
    qs = {k: v for k, v in (('q', q), ('category', cat), ('trang_thai', tt), ('nguoi_dang', nd),
                            ('ordering', ordering)) if v}
    return render(request, 'admin/cms/post_list.html', {
        'posts': posts, 'categories': _ds(call_api(request, 'GET', CMS_SERVICE + 'danhmuc/')),
        'nguoi_dang_ds': nguoi, 'q': q, 'category': cat, 'trang_thai': tt, 'nguoi_dang': nd,
        'ordering': ordering, 'sap_xep': SAP_XEP_ADMIN, 'dem': dem,
        'trang_thai_choices': [('', 'Tất cả')] + [(k, v[0]) for k, v in TRANG_THAI.items()],
        'pt': _phan_trang(page, data.get('count', len(posts)) if isinstance(data, dict) else 0, kich_thuoc),
        'qs': urlencode(qs),
    })


def _du_lieu_bai(request, sua=False):
    P, user = request.POST, request.user
    try:
        thu_tu = int(P.get('thu_tu') or 0)
    except ValueError:
        thu_tu = 0
    data = {
        'tieu_de': (P.get('tieu_de') or '').strip(),
        'noi_dung': P.get('noi_dung') or '',
        'slug': (P.get('slug') or '').strip(),
        'hinh_anh': (P.get('hinh_anh') or '').strip(),
        'summary': (P.get('summary') or '').strip(),
        'category_id': P.get('category') or None,
        'is_published': P.get('is_published') == 'on',
        'noi_bat': P.get('noi_bat') == 'on',
        'thu_tu': thu_tu,
        'ten_nguoi_dang': (P.get('ten_nguoi_dang') or '').strip() or _ten_hien_thi(user),
        'don_vi_nguoi_dang': (P.get('don_vi_nguoi_dang') or '').strip(),
        'ten_nguoi_sua': _ten_hien_thi(user),
        'xoa_anh_bia': P.get('xoa_anh_bia') == 'on',
    }
    if P.get('ngay_dang'):
        data['ngay_dang'] = P['ngay_dang']
    return data


def _gui_bai(request, method, url, data):
    anh = request.FILES.get('anh_bia')
    if anh:
        form = {k: ('' if v is None else v) for k, v in data.items()}   # multipart: '' = bỏ chọn danh mục
        return call_api(request, method, url, data=form,
                        files={'anh_bia': (anh.name, anh, anh.content_type or 'image/jpeg')})
    return call_api(request, method, url, data=data)


def _luu_bai(request, pk=None):
    data = _du_lieu_bai(request, sua=pk is not None)
    if not data['tieu_de']:
        return None, 'Vui lòng nhập tiêu đề.', data
    if pk is None:
        resp = _gui_bai(request, 'POST', CMS_SERVICE + 'baiviet/', data)
        ok = resp is not None and resp.status_code == 201
    else:
        resp = _gui_bai(request, 'PATCH', CMS_SERVICE + f'baiviet/{pk}/', data)
        ok = resp is not None and resp.status_code == 200
    if not ok:
        return None, _loi_api(resp), data
    return _json(resp, {}), '', data


def _form_bai(request, instance, loi_data=None):
    if loi_data:   # giữ lại nội dung vừa nhập khi lưu lỗi
        instance = dict(instance or {}, **{k: v for k, v in loi_data.items() if k != 'category_id'})
        instance['category'] = {'id': int(loi_data['category_id'])} if loi_data.get('category_id') else None
    return render(request, 'admin/cms/post_form.html', {
        'instance': instance, 'categories': _ds(call_api(request, 'GET', CMS_SERVICE + 'danhmuc/')),
        'ten_mac_dinh': _ten_hien_thi(request.user), 'don_vi_mac_dinh': DON_VI_MAC_DINH,
        'max_tep': MAX_TEP_GATEWAY, 'trang_thai_info': TRANG_THAI.get((instance or {}).get('trang_thai') or ''),
    })


def _sau_khi_luu(request, bai, la_moi):
    so_tep, loi_tep = _tai_tep_len(request, 'bai_viet', bai['id'])
    msg = 'Đã đăng bài viết.' if la_moi else 'Đã lưu thay đổi.'
    if so_tep:
        msg += f' Đã tải lên {so_tep} tệp đính kèm.'
    messages.success(request, msg)
    if loi_tep:
        messages.error(request, f'Tệp đính kèm chưa được lưu: {loi_tep}')
    if loi_tep or request.POST.get('_tiep_tuc'):
        return redirect('post_edit', pk=bai['id'])
    return redirect('post_list')


@admin_required
def post_create(request):
    if request.method == 'POST':
        bai, loi, data = _luu_bai(request)
        if bai:
            return _sau_khi_luu(request, bai, True)
        messages.error(request, loi)
        return _form_bai(request, None, data)
    return _form_bai(request, None)


@admin_required
def post_edit(request, pk):
    resp = call_api(request, 'GET', CMS_SERVICE + f'baiviet/{pk}/')
    instance = _json(resp) if resp is not None and resp.status_code == 200 else None
    if not instance:
        messages.error(request, 'Không tìm thấy bài viết.')
        return redirect('post_list')
    if request.method == 'POST':
        bai, loi, data = _luu_bai(request, pk)
        if bai:
            return _sau_khi_luu(request, bai, False)
        messages.error(request, loi)
        return _form_bai(request, instance, data)
    return _form_bai(request, instance)


@admin_required
@require_POST
def post_delete(request, pk):
    resp = call_api(request, 'DELETE', CMS_SERVICE + f'baiviet/{pk}/')
    if resp is not None and resp.status_code == 204:
        messages.success(request, 'Đã xoá bài viết và các tệp đính kèm.')
    else:
        messages.error(request, 'Xoá thất bại.')
    return redirect(url_an_toan(request, request.POST.get('next'), reverse('post_list')))


@admin_required
@require_POST
def post_duplicate(request, pk):
    resp = call_api(request, 'POST', CMS_SERVICE + f'baiviet/{pk}/nhan-ban/',
                    data={'ten_nguoi_dang': _ten_hien_thi(request.user)})
    if resp is not None and resp.status_code == 201:
        messages.success(request, 'Đã tạo bản sao (bản nháp). Sửa nội dung rồi đăng.')
        return redirect('post_edit', pk=_json(resp, {}).get('id'))
    messages.error(request, 'Không nhân bản được bài viết.')
    return redirect('post_list')


@admin_required
@require_POST
def post_quick(request, pk):
    """Thao tác nhanh trên danh sách: đăng / gỡ xuống / ghim / bỏ ghim."""
    hanh_dong = request.POST.get('hanh_dong')
    data = {'dang': {'is_published': True}, 'go': {'is_published': False},
            'ghim': {'noi_bat': True}, 'bo_ghim': {'noi_bat': False}}.get(hanh_dong)
    if data:
        data['ten_nguoi_sua'] = _ten_hien_thi(request.user)
        resp = call_api(request, 'PATCH', CMS_SERVICE + f'baiviet/{pk}/', data=data)
        if resp is not None and resp.status_code == 200:
            messages.success(request, {'dang': 'Đã đăng bài.', 'go': 'Đã chuyển về bản nháp.',
                                       'ghim': 'Đã ghim bài lên đầu.', 'bo_ghim': 'Đã bỏ ghim.'}[hanh_dong])
        else:
            messages.error(request, _loi_api(resp))
    return redirect(url_an_toan(request, request.POST.get('next'), reverse('post_list')))


# --- tệp đính kèm (AJAX trên form soạn bài / văn bản) ---
@admin_required
@require_POST
def cms_tep_xoa(request, tid):
    resp = call_api(request, 'DELETE', CMS_SERVICE + f'tep/{tid}/')
    ok = resp is not None and resp.status_code == 204
    return JsonResponse({'ok': ok, 'loi': '' if ok else 'Không xoá được tệp.'}, status=200 if ok else 400)


@admin_required
@require_POST
def cms_tep_sua(request, tid):
    data = {}
    if 'ten_goc' in request.POST:
        data['ten_goc'] = request.POST['ten_goc'].strip()
    if 'hien_thi_pdf' in request.POST:
        data['hien_thi_pdf'] = request.POST['hien_thi_pdf'] in ('1', 'true', 'on')
    if 'thu_tu' in request.POST:
        try:
            data['thu_tu'] = int(request.POST['thu_tu'])
        except ValueError:
            pass
    resp = call_api(request, 'PATCH', CMS_SERVICE + f'tep/{tid}/', data=data)
    ok = resp is not None and resp.status_code == 200
    return JsonResponse({'ok': ok, 'tep': _json(resp, {}) if ok else None, 'loi': '' if ok else _loi_api(resp)},
                        status=200 if ok else 400)


@admin_required
@require_POST
def cms_tep_them(request):
    """Tải thêm tệp ngay trên form (không cần lưu cả bài). POST: bai_viet|van_ban, tep_moi (nhiều)."""
    loai = 'bai_viet' if request.POST.get('bai_viet') else 'van_ban'
    obj_id = request.POST.get(loai)
    if not obj_id:
        return JsonResponse({'ok': False, 'loi': 'Thiếu bài viết / văn bản.'}, status=400)
    files = _tep_tu_form(request)
    if not files:
        return JsonResponse({'ok': False, 'loi': 'Chưa chọn tệp.'}, status=400)
    resp = call_api(request, 'POST', CMS_SERVICE + 'tep/', data={loai: obj_id}, files=files)
    if resp is not None and resp.status_code == 201:
        return JsonResponse({'ok': True, 'tep': _json(resp, [])})
    return JsonResponse({'ok': False, 'loi': _loi_api(resp, 'Tải tệp thất bại.')}, status=400)


@admin_required
def cms_tep_xem(request, tid):
    """Cán bộ xem / tải tệp (kể cả tệp của bản nháp)."""
    return _chuyen_tiep_tep(CMS_SERVICE + f'tep/{tid}/tai/', _auth_headers(request),
                            inline=request.GET.get('tai') != '1', params={'inline': 1})


# --- ảnh trong trình soạn thảo (CKEditor 4) ---
@admin_required
@require_POST
def cms_anh_tai_len(request):
    # CKEditor chỉ đọc thông báo lỗi khi HTTP 200 -> luôn trả 200, lỗi nằm trong {"uploaded": 0, "error": …}
    f = request.FILES.get('upload') or request.FILES.get('file')
    if not f:
        return JsonResponse({'uploaded': 0, 'error': {'message': 'Chưa chọn ảnh.'}})
    resp = call_api(request, 'POST', CMS_SERVICE + 'anh-tai-len/',
                    files={'upload': (f.name, f, f.content_type or 'image/jpeg')})
    if resp is not None and resp.status_code == 201:
        d = _json(resp, {})
        return JsonResponse({'uploaded': 1, 'fileName': d.get('ten_goc'), 'url': d.get('url')})
    return JsonResponse({'uploaded': 0, 'error': {'message': _loi_api(resp, 'Tải ảnh thất bại.')}})


@admin_required
def cms_anh_list(request):
    resp = call_api(request, 'GET', CMS_SERVICE + 'anh-tai-len/', params={'page': _so_trang(request), 'page_size': 24})
    data = _json(resp, {}) if resp is not None and resp.status_code == 200 else {}
    return JsonResponse({'anh': data.get('results', []) if isinstance(data, dict) else [],
                         'co_sau': bool(isinstance(data, dict) and data.get('next'))})


# ----------------------------------------------------------------------------------------------------------
# QUẢN TRỊ: văn bản quy chế
# ----------------------------------------------------------------------------------------------------------
@admin_required
def van_ban_list(request):
    q, loai = (request.GET.get('q') or '').strip(), request.GET.get('loai') or ''
    params = {k: v for k, v in (('search', q), ('loai', loai)) if v}
    ds = _ds(call_api(request, 'GET', CMS_SERVICE + 'van-ban/', params=params))
    ten_loai = dict(LOAI_VAN_BAN)
    for vb in ds:
        vb['loai_display'] = ten_loai.get(vb.get('loai'), vb.get('loai') or '')
        vb['so_tep'] = len(vb.get('tep_dinh_kem') or []) + (1 if vb.get('file_url') else 0)
    return render(request, 'admin/cms/van_ban_list.html', {'van_ban_list': ds, 'q': q, 'loai': loai,
                                                           'loai_choices': LOAI_VAN_BAN})


def _du_lieu_van_ban(request):
    P = request.POST
    try:
        thu_tu = int(P.get('thu_tu') or 0)
    except ValueError:
        thu_tu = 0
    data = {'tieu_de': (P.get('tieu_de') or '').strip(), 'slug': (P.get('slug') or '').strip(),
            'loai': P.get('loai') or 'QUY_CHE', 'so_hieu': (P.get('so_hieu') or '').strip(),
            'noi_dung': P.get('noi_dung') or '', 'thu_tu': thu_tu, 'is_active': P.get('is_active') == 'on',
            'ten_nguoi_dang': (P.get('ten_nguoi_dang') or '').strip() or _ten_hien_thi(request.user),
            'xoa_file': P.get('xoa_file') == 'on'}
    if P.get('ngay_ban_hanh'):
        data['ngay_ban_hanh'] = P['ngay_ban_hanh']
    return data


def _form_van_ban(request, instance, loi_data=None):
    if loi_data:
        instance = dict(instance or {}, **loi_data)
    return render(request, 'admin/cms/van_ban_form.html', {
        'instance': instance, 'loai_choices': LOAI_VAN_BAN, 'ten_mac_dinh': _ten_hien_thi(request.user),
        'max_tep': MAX_TEP_GATEWAY})


def _luu_van_ban(request, pk=None):
    data = _du_lieu_van_ban(request)
    if not data['tieu_de']:
        return None, 'Vui lòng nhập tiêu đề văn bản.', data
    url = CMS_SERVICE + ('van-ban/' if pk is None else f'van-ban/{pk}/')
    method = 'POST' if pk is None else 'PATCH'
    f = request.FILES.get('file_dinh_kem')
    if f:
        resp = call_api(request, method, url, data={k: ('' if v is None else v) for k, v in data.items()},
                        files={'file_dinh_kem': (f.name, f, f.content_type or 'application/octet-stream')})
    else:
        resp = call_api(request, method, url, data=data)
    if resp is None or resp.status_code not in (200, 201):
        return None, _loi_api(resp), data
    return _json(resp, {}), '', data


def _sau_khi_luu_van_ban(request, vb, la_moi):
    so_tep, loi_tep = _tai_tep_len(request, 'van_ban', vb['id'])
    messages.success(request, ('Đã thêm văn bản.' if la_moi else 'Đã lưu văn bản.')
                     + (f' Đã tải lên {so_tep} tệp.' if so_tep else ''))
    if loi_tep:
        messages.error(request, f'Tệp đính kèm chưa được lưu: {loi_tep}')
    if loi_tep or request.POST.get('_tiep_tuc'):
        return redirect('van_ban_edit', pk=vb['id'])
    return redirect('van_ban_list')


@admin_required
def van_ban_create(request):
    if request.method == 'POST':
        vb, loi, data = _luu_van_ban(request)
        if vb:
            return _sau_khi_luu_van_ban(request, vb, True)
        messages.error(request, loi)
        return _form_van_ban(request, None, data)
    return _form_van_ban(request, None)


@admin_required
def van_ban_edit(request, pk):
    resp = call_api(request, 'GET', CMS_SERVICE + f'van-ban/{pk}/')
    instance = _json(resp) if resp is not None and resp.status_code == 200 else None
    if not instance:
        messages.error(request, 'Không tìm thấy văn bản.')
        return redirect('van_ban_list')
    if request.method == 'POST':
        vb, loi, data = _luu_van_ban(request, pk)
        if vb:
            return _sau_khi_luu_van_ban(request, vb, False)
        messages.error(request, loi)
        return _form_van_ban(request, instance, data)
    return _form_van_ban(request, instance)


@admin_required
@require_POST
def van_ban_delete(request, pk):
    resp = call_api(request, 'DELETE', CMS_SERVICE + f'van-ban/{pk}/')
    if resp is not None and resp.status_code == 204:
        messages.success(request, 'Đã xoá văn bản.')
    else:
        messages.error(request, 'Xoá thất bại.')
    return redirect('van_ban_list')


@admin_required
def van_ban_file_admin(request, pk):
    return _chuyen_tiep_tep(CMS_SERVICE + f'van-ban/{pk}/file/', _auth_headers(request),
                            inline=request.GET.get('tai') != '1', params={'inline': 1})


# ----------------------------------------------------------------------------------------------------------
# CỔNG THÔNG TIN
# ----------------------------------------------------------------------------------------------------------
def _headers_xem(request):
    """Cán bộ xem trước được bản nháp; sinh viên / khách chỉ thấy bài công khai."""
    return _auth_headers(request) if _la_can_bo(request) else _svc_headers()


def post_list_portal(request, slug=None):
    q = (request.GET.get('q') or '').strip()
    sx = request.GET.get('sx') if request.GET.get('sx') in ('moi_nhat', 'xem_nhieu') else 'moi_nhat'
    page, kich_thuoc = _so_trang(request), 12
    categories = [c for c in _danh_muc() if c.get('is_active', True)]
    category = None
    if slug:
        category = next((c for c in categories if c.get('slug') == slug), None)
        if not category:
            raise Http404('Không tìm thấy danh mục')
    params = {'gon': 1, 'page': page, 'page_size': kich_thuoc, 'ordering': sx}
    if q:
        params['search'] = q
    if slug:
        params['category__slug'] = slug
    data, posts = {}, []
    try:
        r = requests.get(CMS_SERVICE + 'baiviet/', params=params, headers=_svc_headers(), timeout=6)
        if r.status_code == 404 and page > 1:
            params['page'] = page = 1
            r = requests.get(CMS_SERVICE + 'baiviet/', params=params, headers=_svc_headers(), timeout=6)
        data = r.json() if r.status_code == 200 else {}
        posts = data.get('results', []) if isinstance(data, dict) else []
    except (requests.RequestException, ValueError):
        pass
    xem_nhieu = []
    try:
        r = requests.get(CMS_SERVICE + 'baiviet/', params={'gon': 1, 'limit': 5, 'ordering': 'xem_nhieu'},
                         headers=_svc_headers(), timeout=5)
        xem_nhieu = [p for p in _ds(r) if p.get('luot_xem')]
    except requests.RequestException:
        pass
    qs = urlencode({k: v for k, v in (('q', q), ('sx', sx if sx != 'moi_nhat' else '')) if v})
    return render(request, 'students/post_list.html', {
        'posts': posts, 'categories': categories, 'category': category, 'query': q, 'sx': sx,
        'pt': _phan_trang(page, data.get('count', 0) if isinstance(data, dict) else 0, kich_thuoc),
        'qs': qs, 'xem_nhieu': xem_nhieu,
    })


def post_list_by_category(request, slug):
    return post_list_portal(request, slug=slug)


def post_detail(request, slug):
    try:
        r = requests.get(CMS_SERVICE + 'baiviet/', params={'slug': slug}, headers=_headers_xem(request), timeout=6)
        ds = _ds(r)
    except requests.RequestException:
        ds = []
    post = ds[0] if ds else None
    if not post:
        raise Http404('Không tìm thấy bài viết')
    _gan_trang_thai([post])

    # Lượt xem: một lần / phiên, bỏ qua bot; bản nháp không được đếm (CMS trả 404 với token dịch vụ)
    if post.get('trang_thai') == 'DA_DANG' and not _la_bot(request) \
            and _danh_dau_phien(request, 'cms_da_xem', post['id']):
        try:
            rx = requests.post(CMS_SERVICE + f"baiviet/{post['id']}/xem/", headers=_svc_headers(), timeout=3)
            if rx.status_code == 200:
                post['luot_xem'] = _json(rx, {}).get('luot_xem', post.get('luot_xem'))
        except requests.RequestException:
            pass

    cung_muc, moi_nhat = [], []
    try:
        if post.get('category'):
            r = requests.get(CMS_SERVICE + 'baiviet/', params={
                'gon': 1, 'limit': 4, 'category': post['category']['id'], 'exclude': post['id']},
                headers=_svc_headers(), timeout=5)
            cung_muc = _ds(r)
        r = requests.get(CMS_SERVICE + 'baiviet/', params={
            'gon': 1, 'limit': 5, 'ordering': 'moi_nhat_thuan',
            'exclude': ','.join(str(x) for x in [post['id']] + [p['id'] for p in cung_muc])},
            headers=_svc_headers(), timeout=5)
        moi_nhat = _ds(r)
        quick_links = [x for x in _ds(requests.get(CMS_SERVICE + 'quicklink/', headers=_svc_headers(), timeout=5))
                       if x.get('is_active', True)]
    except requests.RequestException:
        quick_links = []

    tep = post.get('tep_dinh_kem') or []
    url = request.build_absolute_uri()
    get_token(request)   # cookie CSRF cho nút chia sẻ (khách chưa đăng nhập)
    return render(request, 'students/post_detail.html', {
        'post': post, 'tep_dinh_kem': tep, 'so_tep': len(tep),
        'pdf_hien_thi': [t for t in tep if t.get('la_pdf') and t.get('hien_thi_pdf')],
        'related_posts': cung_muc, 'latest_posts': moi_nhat, 'quick_links': quick_links,
        'share_url': url, 'share_url_q': quote(url, safe=''), 'og_image': _tuyet_doi(request, post.get('anh_hien_thi')),
        'xem_truoc': post.get('trang_thai') != 'DA_DANG',
    })


@require_POST
def post_chia_se(request, slug):
    kenh = request.POST.get('kenh') or 'khac'
    try:
        r = requests.get(CMS_SERVICE + 'baiviet/', params={'slug': slug, 'gon': 1}, headers=_svc_headers(), timeout=5)
        ds = _ds(r)
    except requests.RequestException:
        ds = []
    if not ds:
        return JsonResponse({'ok': False}, status=404)
    bai = ds[0]
    if _la_bot(request) or not _danh_dau_phien(request, 'cms_da_chia_se', f"{bai['id']}:{kenh}"):
        return JsonResponse({'ok': True, 'luot_chia_se': bai.get('luot_chia_se', 0), 'trung': True})
    try:
        r = requests.post(CMS_SERVICE + f"baiviet/{bai['id']}/chia-se/", json={'kenh': kenh},
                          headers=_svc_headers(), timeout=4)
        return JsonResponse({'ok': r.status_code == 200, 'luot_chia_se': _json(r, {}).get('luot_chia_se')})
    except requests.RequestException:
        return JsonResponse({'ok': False}, status=502)


def tep_xem(request, tid):
    """Hiển thị PDF / ảnh đính kèm (trình xem PDF trong bài gọi vào đây). Không cộng lượt tải."""
    return _chuyen_tiep_tep(CMS_SERVICE + f'tep/{tid}/tai/', _headers_xem(request), inline=True,
                            params={'inline': 1})


def tep_tai(request, tid):
    """Tải tệp đính kèm về máy – cộng lượt tải (một lần / phiên / tệp)."""
    dem = not _la_bot(request) and _danh_dau_phien(request, 'cms_da_tai', tid)
    return _chuyen_tiep_tep(CMS_SERVICE + f'tep/{tid}/tai/', _headers_xem(request), inline=False,
                            params={'dem': 1} if dem else None)


def quy_che_list(request):
    q, loai = (request.GET.get('q') or '').strip(), request.GET.get('loai') or ''
    params = {k: v for k, v in (('search', q), ('loai', loai)) if v}
    try:
        ds = _ds(requests.get(CMS_SERVICE + 'van-ban/', params=params, headers=_headers_xem(request), timeout=6))
    except requests.RequestException:
        ds = []
    ten_loai = dict(LOAI_VAN_BAN)
    for vb in ds:
        vb['get_loai_display'] = ten_loai.get(vb.get('loai'), vb.get('loai') or '')
        vb['so_tep'] = len(vb.get('tep_dinh_kem') or []) + (1 if vb.get('file_url') else 0)
    return render(request, 'students/quy_che_list.html', {
        'van_ban_list': ds, 'loai_hien_tai': loai, 'loai_choices': LOAI_VAN_BAN, 'q': q})


def _lay_van_ban(request, slug):
    try:
        ds = _ds(requests.get(CMS_SERVICE + 'van-ban/', params={'slug': slug}, headers=_headers_xem(request),
                              timeout=6))
    except requests.RequestException:
        ds = []
    if not ds:
        raise Http404('Không tìm thấy văn bản')
    return ds[0]


def quy_che_detail(request, slug):
    vb = _lay_van_ban(request, slug)
    vb['get_loai_display'] = dict(LOAI_VAN_BAN).get(vb.get('loai'), vb.get('loai') or '')
    if vb.get('is_active') and not _la_bot(request) and _danh_dau_phien(request, 'cms_vb_da_xem', vb['id']):
        try:
            requests.post(CMS_SERVICE + f"van-ban/{vb['id']}/xem/", headers=_svc_headers(), timeout=3)
        except requests.RequestException:
            pass
    tep = vb.get('tep_dinh_kem') or []
    tep_goc = None
    if vb.get('file_ten'):
        tep_goc = {'ten': vb['file_ten'], 'url': reverse('students:quy_che_tep_goc', args=[vb['slug']]),
                   'la_pdf': vb['file_ten'].lower().endswith('.pdf')}
    return render(request, 'students/quy_che_detail.html', {
        'van_ban': vb, 'tep_dinh_kem': tep, 'tep_goc': tep_goc, 'so_tep': len(tep) + (1 if tep_goc else 0),
        'pdf_hien_thi': [t for t in tep if t.get('la_pdf') and t.get('hien_thi_pdf')]})


def quy_che_tep_goc(request, slug):
    """Tệp đính kèm kiểu cũ của văn bản (một tệp). ?xem=1 hiển thị PDF trực tiếp."""
    vb = _lay_van_ban(request, slug)
    return _chuyen_tiep_tep(CMS_SERVICE + f"van-ban/{vb['id']}/file/", _headers_xem(request),
                            inline=request.GET.get('xem') == '1', params={'inline': 1})


# ----------------------------------------------------------------------------------------------------------
# /media/ an toàn: chỉ phục vụ ảnh công khai (ảnh bìa, ảnh trong bài, thông báo đợt thi) và ảnh đại diện
# (phải đăng nhập). Minh chứng chứng chỉ, tệp yêu cầu hỗ trợ, tệp đính kèm… KHÔNG đi qua đây – mỗi loại có
# đường dẫn riêng kiểm tra quyền.
# ----------------------------------------------------------------------------------------------------------
MEDIA_CONG_KHAI = ('cms/anh_bia/', 'cms/anh/', 'announcements/')
MEDIA_CAN_DANG_NHAP = ('avatars/',)


def media_an_toan(request, path):
    path = (path or '').replace('\\', '/')
    phan = path.split('/')
    if not path or path.startswith('/') or '..' in phan or '' in phan[:-1] or phan[0].startswith('.'):
        raise Http404
    if path.startswith(MEDIA_CAN_DANG_NHAP):
        if not request.user.is_authenticated:
            raise Http404
        cache = 'private, max-age=3600'
    elif path.startswith(MEDIA_CONG_KHAI):
        cache = 'public, max-age=86400'
    else:
        raise Http404
    root = os.path.realpath(str(settings.MEDIA_ROOT))
    full = os.path.realpath(os.path.join(root, *phan))
    if not full.startswith(root + os.sep) or not os.path.isfile(full):
        raise Http404
    ctype = mimetypes.guess_type(full)[0] or 'application/octet-stream'
    inline = ctype in INLINE_CMS
    resp = FileResponse(open(full, 'rb'), content_type=ctype if inline else 'application/octet-stream',
                        as_attachment=not inline, filename=os.path.basename(full))
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Cache-Control'] = cache
    return resp


def duong_dan_bai(slug):
    return reverse('students:post_detail', args=[slug])
