"""Danh mục Khóa học và Học kỳ (thuyết minh Nội dung 4: quản trị danh mục khoa, lớp, ngành, khóa học, học kỳ...).
Dữ liệu ở student-service: /api/khoa-hoc/, /api/hoc-ky/. Thêm / sửa / xoá trên một trang, form trong hộp thoại."""
from datetime import date

from django.contrib import messages
from django.shortcuts import redirect, render

from .access import admin_required
from .views import STUDENT_SERVICE, call_api


def _bao(request, resp, ok, thanh_cong):
    if resp is not None and resp.status_code in ok:
        messages.success(request, thanh_cong)
        return True
    if resp is None:
        messages.error(request, 'Không kết nối được student-service (cổng 8001).')
        return False
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if isinstance(data, dict) and data.get('detail'):
        messages.error(request, data['detail'])
    elif isinstance(data, dict) and data:
        loi = []
        for v in data.values():
            loi.extend(v if isinstance(v, list) else [v])
        messages.error(request, ' '.join(str(x) for x in loi) or 'Dữ liệu chưa hợp lệ.')
    else:
        messages.error(request, f'Thao tác thất bại (mã {resp.status_code}).')
    return False


def _ds(request, path):
    resp = call_api(request, 'GET', STUDENT_SERVICE + path)
    if resp is None or resp.status_code != 200:
        messages.error(request, 'Không tải được danh mục từ student-service.')
        return []
    return resp.json()


def _ngay(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


@admin_required
def khoa_hoc_list(request):
    if request.method == 'POST':
        pk, action = request.POST.get('id', ''), request.POST.get('action')
        if action == 'delete' and pk.isdigit():
            _bao(request, call_api(request, 'DELETE', STUDENT_SERVICE + f'khoa-hoc/{pk}/'), (204,), 'Đã xoá khóa học.')
        else:
            data = {'ma': request.POST.get('ma', '').strip(), 'nam_nhap_hoc': request.POST.get('nam_nhap_hoc') or None,
                    'nam_tot_nghiep_du_kien': request.POST.get('nam_tot_nghiep_du_kien') or None,
                    'ghi_chu': request.POST.get('ghi_chu', '').strip(), 'is_active': request.POST.get('is_active') == 'on'}
            if pk.isdigit():
                _bao(request, call_api(request, 'PUT', STUDENT_SERVICE + f'khoa-hoc/{pk}/', data=data), (200,),
                     f"Đã cập nhật khóa {data['ma'].upper()}.")
            else:
                _bao(request, call_api(request, 'POST', STUDENT_SERVICE + 'khoa-hoc/', data=data), (201,),
                     f"Đã thêm khóa {data['ma'].upper()}.")
        return redirect('khoa_hoc_list')
    rows = _ds(request, 'khoa-hoc/')
    nam_nay = date.today().year
    return render(request, 'admin/system/khoa_hoc_list.html', {
        'rows': rows, 'goi_y_nam': nam_nay, 'goi_y_ma': f'K{nam_nay - 1955}',
        'dang_dao_tao': sum(1 for r in rows if r.get('is_active'))})


@admin_required
def hoc_ky_list(request):
    if request.method == 'POST':
        pk, action = request.POST.get('id', ''), request.POST.get('action')
        if action == 'delete' and pk.isdigit():
            _bao(request, call_api(request, 'DELETE', STUDENT_SERVICE + f'hoc-ky/{pk}/'), (204,), 'Đã xoá học kỳ.')
        else:
            data = {'nam_hoc': request.POST.get('nam_hoc', '').strip(), 'loai': request.POST.get('loai', ''),
                    'ngay_bat_dau': request.POST.get('ngay_bat_dau') or None,
                    'ngay_ket_thuc': request.POST.get('ngay_ket_thuc') or None,
                    'ghi_chu': request.POST.get('ghi_chu', '').strip()}
            if pk.isdigit():
                _bao(request, call_api(request, 'PUT', STUDENT_SERVICE + f'hoc-ky/{pk}/', data=data), (200,),
                     'Đã cập nhật học kỳ.')
            else:
                _bao(request, call_api(request, 'POST', STUDENT_SERVICE + 'hoc-ky/', data=data), (201,), 'Đã thêm học kỳ.')
        return redirect('hoc_ky_list')
    rows = _ds(request, 'hoc-ky/')
    for r in rows:
        r['bd'], r['kt'] = _ngay(r.get('ngay_bat_dau')), _ngay(r.get('ngay_ket_thuc'))
    y = date.today().year
    return render(request, 'admin/system/hoc_ky_list.html', {
        'rows': rows, 'goi_y_nam_hoc': f'{y}-{y + 1}' if date.today().month >= 8 else f'{y - 1}-{y}',
        'loai_choices': [('HK1', 'Học kỳ 1'), ('HK2', 'Học kỳ 2'), ('HE', 'Học kỳ hè')]})


def hoc_ky_cho_form(request):
    """Danh sách học kỳ (mới nhất trước) cho ô chọn ở form tạo / sửa đợt; học kỳ hiện tại đứng đầu và được chọn sẵn."""
    resp = call_api(request, 'GET', STUDENT_SERVICE + 'hoc-ky/')
    try:
        rows = resp.json() if resp is not None and resp.status_code == 200 else []
    except ValueError:
        rows = []
    return sorted(rows, key=lambda r: not r.get('hien_tai'))
