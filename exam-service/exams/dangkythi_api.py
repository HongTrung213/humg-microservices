# -*- coding: utf-8 -*-
"""API đăng ký dự thi CĐR.

- /api/dangkythi/...                 : cán bộ Trung tâm qua Gateway – cấu hình đợt, tài khoản nhận lệ phí, danh sách,
                                       nhập hộ, đối soát (sao kê / file đánh x), hoàn lệ phí, xuất Excel.
- /api/dangkythi/sv/<mssv>/...        : Gateway gọi bằng token dịch vụ thay mặt sinh viên ĐÃ ĐĂNG NHẬP, sau khi đã kiểm tra
                                       sinh viên CHƯA ĐẠT môn của đợt.
- /api/dangkythi/bao-co/             : ngân hàng báo có (khi Nhà trường ký API). Tắt khi chưa đặt BAO_CO_SECRET.
"""
import hmac
import os

from django.http import Http404, HttpResponse
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response

from . import dangkythi as dk
from .models import DangKyThi as DK

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class CanBoTrungTam(BasePermission):
    message = 'Chỉ cán bộ Trung tâm được thao tác đăng ký dự thi.'

    def has_permission(self, request, view):
        return (getattr(getattr(request, 'user', None), 'role', '') or '') in ('admin', 'staff', 'service')


class ChiDichVu(BasePermission):
    message = 'Chỉ Gateway được gọi thay mặt sinh viên.'

    def has_permission(self, request, view):
        return (getattr(getattr(request, 'user', None), 'role', '') or '') == 'service'


def _loi(msg, status=400):
    return Response({'detail': str(msg)}, status=status)


def _ten(request):
    u = getattr(request, 'user', None)
    return '' if getattr(u, 'is_service', False) else (getattr(u, 'username', '') or '')


def _ids(data):
    raw = data.get('ids') or []
    if isinstance(raw, str):
        raw = [x for x in raw.replace(';', ',').split(',') if x.strip()]
    try:
        return [int(x) for x in raw]
    except (TypeError, ValueError):
        raise dk.DangKyThiError('Danh sách chọn không hợp lệ.')


def _excel(data, ten):
    resp = HttpResponse(data, content_type=XLSX)
    resp['Content-Disposition'] = f'attachment; filename="{ten}"'
    return resp


# ====================================================================== CÁN BỘ
@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def cac_dot(request):
    return Response({'dot': dk.cac_dot(), 'tai_khoan': dk.tai_khoan_dict(),
                     'cho_hoan': DK.objects.filter(trang_thai=DK.TrangThai.CHO_HOAN_TIEN).count()})


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def danh_sach(request, dot_id):
    try:
        return Response(dk.danh_sach(dot_id, request.query_params))
    except dk.DangKyThiError as exc:
        return _loi(exc, 404)


@api_view(['PATCH'])
@permission_classes([CanBoTrungTam])
def cau_hinh(request, dot_id):
    try:
        dot = dk.cap_nhat_cau_hinh(dot_id, request.data)
    except dk.DangKyThiError as exc:
        return _loi(exc)
    return Response({'message': f'Đã lưu cấu hình đăng ký đợt "{dot.ten_dot}".', **dk.dot_dict(dot)})


@api_view(['GET', 'PATCH'])
@permission_classes([CanBoTrungTam])
def tai_khoan(request):
    if request.method == 'PATCH':
        try:
            ch = dk.cap_nhat_tai_khoan(request.data, _ten(request))
        except dk.DangKyThiError as exc:
            return _loi(exc)
        return Response({'message': 'Đã lưu tài khoản nhận lệ phí. Hãy quét thử mã QR bằng app ngân hàng trước khi mở '
                                    'đăng ký.', **dk.tai_khoan_dict(ch)})
    return Response(dk.tai_khoan_dict())


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def them(request, dot_id):
    try:
        x = dk.can_bo_them(dot_id, request.data, _ten(request))
    except dk.DangKyThiError as exc:
        return _loi(exc)
    return Response({'message': f'Đã thêm đăng ký {x.ma_dang_ky} – {x.ho_ten} ({x.ma_sv}).', **dk.dang_ky_dict(x)},
                    status=201)


@api_view(['PATCH'])
@permission_classes([CanBoTrungTam])
def hinh_thuc(request, dk_id):
    try:
        x = dk.doi_hinh_thuc(dk_id, request.data, _ten(request))
    except dk.DangKyThiError as exc:
        return _loi(exc)
    d = dk.dang_ky_dict(x)
    return Response({'message': f'Đã sửa {x.ma_dang_ky}: {d["hinh_thuc_label"]} – phải nộp {d["so_tien_phai_nop_text"]} '
                                f'({d["ma_le_phi"]}).', **d})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def doi_trang_thai(request):
    """{ids: [...]} hoặc {tat_ca: 1, dot_id, trang_thai_loc, q}."""
    d = request.data
    try:
        if str(d.get('tat_ca') or '') in ('1', 'true', 'True'):
            dot = dk.lay_dot(d.get('dot_id'))
            qs = dk.loc(dot, {'trang_thai': d.get('trang_thai_loc'), 'q': d.get('q')})
        else:
            ids = _ids(d)
            if not ids:
                raise dk.DangKyThiError('Chọn ít nhất một đăng ký.')
            qs = DK.objects.filter(pk__in=ids)
        ok, bo_qua = dk.doi_trang_thai(qs, d.get('trang_thai'), _ten(request), d.get('ly_do') or '',
                                       d.get('so_tien_hoan'))
    except dk.DangKyThiError as exc:
        return _loi(exc)
    msg = f'Đã chuyển {ok} đăng ký sang "{dk.TEN_TT.get(d.get("trang_thai"), "")}".'
    if bo_qua:
        msg += f' Bỏ qua {len(bo_qua)}: ' + ', '.join(bo_qua[:10]) + ('…' if len(bo_qua) > 10 else '')
    return Response({'message': msg, 'ok': ok, 'bo_qua': bo_qua})


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat_doi_soat(request, dot_id):
    try:
        dot, data = dk.xuat_doi_soat(dot_id)
    except dk.DangKyThiError as exc:
        return _loi(exc, 404)
    return _excel(data, f'DangKyThi_{dot.ma_dot}.xlsx')


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat_du_thi(request, dot_id):
    try:
        dot, data = dk.xuat_du_thi(dot_id)
    except dk.DangKyThiError as exc:
        return _loi(exc, 404)
    return _excel(data, f'DanhSachDuThi_{dot.ma_dot}.xlsx')


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat_hoan_tien(request):
    tt = request.query_params.get('trang_thai') or 'CHO_HOAN_TIEN'
    if tt not in ('CHO_HOAN_TIEN', 'DA_HOAN_TIEN'):
        return _loi('Trạng thái không hợp lệ.')
    return _excel(dk.xuat_hoan_tien(tt), f'HoanLePhi_{tt}.xlsx')


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def doi_soat_xem_truoc(request, dot_id):
    f = request.FILES.get('file')
    if not f:
        return _loi('Chưa chọn file.')
    try:
        return Response(dk.xem_truoc_doi_soat(dot_id, f))
    except dk.DangKyThiError as exc:
        return _loi(exc)


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sao_ke_xem_truoc(request):
    f = request.FILES.get('file')
    if not f:
        return _loi('Chưa chọn file sao kê.')
    try:
        return Response(dk.xem_truoc_sao_ke(f))
    except dk.DangKyThiError as exc:
        return _loi(exc)


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sao_ke_xac_nhan(request):
    gds = request.data.get('giao_dich') or []
    if not isinstance(gds, list) or not gds:
        return _loi('Không có giao dịch để ghi nhận.')
    dem = dk.xac_nhan_sao_ke(gds, _ten(request))
    return Response({'message': f'Đã xác nhận nộp lệ phí cho {dem["KHOP"]} đăng ký từ sao kê.'
                                + (f' {dem["THIEU_TIEN"]} giao dịch chuyển thiếu cần kiểm tra.' if dem['THIEU_TIEN'] else '')
                                + (f' Bỏ qua {dem["TRUNG"]} giao dịch đã ghi nhận trước đó.' if dem['TRUNG'] else ''),
                     'dem': dem})


# ====================================================================== NGÂN HÀNG BÁO CÓ
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def bao_co(request):
    """Ngân hàng gọi khi tài khoản nhận lệ phí có tiền vào: header X-Bao-Co-Key, JSON {ma_giao_dich, so_tien, noi_dung,
    thoi_gian}. Mỗi ngân hàng có định dạng riêng – khi ký hợp đồng chỉ cần đổi phần đọc dữ liệu ở đây."""
    secret = os.getenv('BAO_CO_SECRET', '')
    if not secret:
        raise Http404
    if not hmac.compare_digest(request.headers.get('X-Bao-Co-Key', ''), secret):
        return _loi('Sai khóa xác thực.', 403)
    d = request.data
    so_tien = dk._so_tien(d.get('so_tien'))
    ma = dk._chuoi(d.get('ma_giao_dich'), 60)
    if not ma or so_tien <= 0:
        return _loi('Thiếu mã giao dịch hoặc số tiền.')
    kq, x = dk.ghi_nhan({'ma_giao_dich': ma, 'so_tien': so_tien, 'noi_dung': str(d.get('noi_dung') or '')[:300],
                         'thoi_gian': dk._chuoi(d.get('thoi_gian'), 40)}, 'API')
    return Response({'ket_qua': kq, 'ma_dang_ky': x.ma_dang_ky if x else ''})


# ====================================================================== SINH VIÊN (qua Gateway)
@api_view(['GET'])
@permission_classes([ChiDichVu])
def sv_tong_quan(request, ma_sv):
    sv_id = str(request.query_params.get('sinh_vien_id') or '')
    return Response(dk.sv_tong_quan(ma_sv, int(sv_id) if sv_id.isdigit() else None))


@api_view(['POST'])
@permission_classes([ChiDichVu])
def sv_dang_ky(request, ma_sv, dot_id):
    try:
        x = dk.sinh_vien_dang_ky(dot_id, ma_sv, request.data)
    except dk.DangKyThiError as exc:
        return _loi(exc)
    return Response({'message': f'Đã đăng ký dự thi "{x.dot.ten_dot}" – mã đăng ký {x.ma_dang_ky}. Quét mã QR để nộp '
                                'lệ phí; Trung tâm xác nhận sau khi nhận được tiền.', **dk.dang_ky_dict(x)}, status=201)


@api_view(['POST'])
@permission_classes([ChiDichVu])
def sv_huy(request, ma_sv, dk_id):
    try:
        x = dk.sinh_vien_huy(ma_sv, dk_id)
    except dk.DangKyThiError as exc:
        return _loi(exc)
    if x.trang_thai == DK.TrangThai.CHO_HOAN_TIEN:
        return Response({'message': f'Đã gửi yêu cầu hủy {x.ma_dang_ky}. Lệ phí sẽ được hoàn về tài khoản bạn đã chuyển '
                                    'sau khi Nhà trường xử lý.'})
    return Response({'message': f'Đã hủy đăng ký {x.ma_dang_ky}.'})
