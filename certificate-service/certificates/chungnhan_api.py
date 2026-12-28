# -*- coding: utf-8 -*-
"""API đăng ký nhận chứng nhận Tin học, Ngoại ngữ.

- /api/chungnhan/...               : cán bộ Trung tâm qua Gateway – danh sách theo tháng, thêm hộ, đổi trạng thái, xuất Excel.
- /api/chungnhan/sv/<mssv>/...      : Gateway gọi bằng token dịch vụ thay mặt sinh viên ĐÃ ĐĂNG NHẬP (MSSV lấy từ tài khoản),
                                      sau khi đã kiểm tra sinh viên đạt CĐR.
Dữ liệu có ngày sinh, SĐT nên chỉ admin, staff và token dịch vụ được gọi.
"""
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from . import chungnhan as cn
from .models import DangKyChungNhan as DK

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class CanBoTrungTam(BasePermission):
    message = 'Chỉ cán bộ Trung tâm được thao tác đăng ký chứng nhận.'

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
        raise cn.ChungNhanError('Danh sách chọn không hợp lệ.')


# ====================================================================== CÁN BỘ
@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def danh_sach(request):
    return Response(cn.danh_sach(request.query_params))


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def dem(request):
    return Response(cn.dem_cho_xu_ly())


@api_view(['GET', 'PATCH'])
@permission_classes([CanBoTrungTam])
def cau_hinh(request):
    if request.method == 'PATCH':
        try:
            ch = cn.cap_nhat_cau_hinh(request.data, _ten(request))
        except cn.ChungNhanError as exc:
            return _loi(exc)
        return Response({'message': 'Đã lưu cấu hình đăng ký chứng nhận.', **cn.cau_hinh_dict(ch)})
    return Response(cn.cau_hinh_dict())


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def them(request):
    try:
        ds = cn.can_bo_them(request.data, _ten(request))
    except cn.ChungNhanError as exc:
        return _loi(exc)
    ma = ', '.join(f'{x.ma_dang_ky} ({x.get_loai_display()})' for x in ds)
    return Response({'message': f'Đã thêm đăng ký {ma} – {ds[0].ho_ten} ({ds[0].ma_sv}).',
                     'rows': [cn.dang_ky_dict(x) for x in ds]}, status=201)


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def doi_trang_thai(request):
    """{ids: [...]} hoặc {tat_ca: 1, ky, loai, trang_thai_loc, q} (áp dụng cho mọi kết quả đang lọc)."""
    d = request.data
    try:
        if str(d.get('tat_ca') or '') in ('1', 'true', 'True'):
            qs, _ = cn.loc({'ky': d.get('ky'), 'loai': d.get('loai'), 'q': d.get('q'),
                            'trang_thai': d.get('trang_thai_loc')})
        else:
            ids = _ids(d)
            if not ids:
                raise cn.ChungNhanError('Chọn ít nhất một đăng ký.')
            qs = DK.objects.filter(pk__in=ids)
        ok, bo_qua = cn.doi_trang_thai(qs, d.get('trang_thai'), _ten(request), d.get('ly_do') or '',
                                       d.get('nguoi_nhan_ho') or '')
    except cn.ChungNhanError as exc:
        return _loi(exc)
    msg = f'Đã chuyển {ok} đăng ký sang "{cn.TEN_TT.get(d.get("trang_thai"), "")}".'
    if bo_qua:
        msg += f' Bỏ qua {len(bo_qua)}: ' + ', '.join(bo_qua[:10]) + ('…' if len(bo_qua) > 10 else '')
    return Response({'message': msg, 'ok': ok, 'bo_qua': bo_qua})


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat(request):
    p = request.query_params
    qs, _ = cn.loc(p)
    ten = 'Đăng ký chứng nhận' + (f' tháng {cn.ky_label(p.get("ky"))}' if p.get('ky') else '') + (
        f' – {cn.TEN_TT[p["trang_thai"]]}' if p.get('trang_thai') in cn.TEN_TT else '')
    resp = HttpResponse(cn.xuat_excel(qs, ten), content_type=XLSX)
    resp['Content-Disposition'] = f'attachment; filename="DangKyChungNhan_{p.get("ky") or "tat-ca"}.xlsx"'
    return resp


# ====================================================================== SINH VIÊN (qua Gateway)
@api_view(['GET'])
@permission_classes([ChiDichVu])
def sv_tong_quan(request, ma_sv):
    regs = DK.objects.filter(ma_sv=ma_sv).order_by('-ngay_dang_ky', '-id')[:30]
    return Response({'cau_hinh': cn.cau_hinh_dict(), 'dang_ky': [cn.dang_ky_dict(x) for x in regs]})


@api_view(['POST'])
@permission_classes([ChiDichVu])
def sv_dang_ky(request, ma_sv):
    try:
        ds = cn.sinh_vien_dang_ky(ma_sv, request.data)
    except cn.ChungNhanError as exc:
        return _loi(exc)
    ma = ', '.join(f'{x.ma_dang_ky} ({x.get_loai_display()})' for x in ds)
    return Response({'message': f'Đã ghi nhận đăng ký chứng nhận: {ma}. Dự kiến nhận {cn.du_kien_nhan(ds[0].ky)}; '
                                'theo dõi trạng thái tại trang này.', 'rows': [cn.dang_ky_dict(x) for x in ds]},
                    status=201)


@api_view(['POST'])
@permission_classes([ChiDichVu])
def sv_huy(request, ma_sv, dk_id):
    try:
        dk = cn.sinh_vien_huy(ma_sv, dk_id)
    except cn.ChungNhanError as exc:
        return _loi(exc)
    return Response({'message': f'Đã hủy đăng ký {dk.ma_dang_ky}.'})
