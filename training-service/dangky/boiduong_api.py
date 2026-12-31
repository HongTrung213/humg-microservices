"""API đăng ký lớp bồi dưỡng chuẩn đầu ra.

- /api/dangky/bd/...                : cán bộ Trung tâm qua Gateway – cấu hình, danh sách, đối soát, phân lớp.
- /api/dangky/bd/sv/<mssv>/...       : Gateway gọi bằng token dịch vụ thay mặt sinh viên ĐÃ ĐĂNG NHẬP (MSSV lấy từ tài khoản).
"""
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from . import boiduong as bd
from .api import XLSX, CanBoTrungTam, _dt, _file, _loi, _ten
from .models import LOAI_BD, Campaign, DangKyBoiDuong


def _ids(data):
    raw = data.get('ids') or []
    if isinstance(raw, str):
        raw = [x for x in raw.replace(';', ',').split(',') if x.strip()]
    try:
        return [int(x) for x in raw]
    except (TypeError, ValueError):
        raise bd.BoiDuongError('Danh sách chọn không hợp lệ.')


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def cau_hinh_list(request):
    return Response([bd.cau_hinh_dict(ch) for ch in bd.tat_ca_cau_hinh()])


@api_view(['GET', 'PATCH'])
@permission_classes([CanBoTrungTam])
def cau_hinh_detail(request, loai):
    try:
        ch = bd.cau_hinh(loai)
        if request.method == 'PATCH':
            ch = bd.cap_nhat_cau_hinh(loai, request.data, _ten(request))
            return Response({'message': f'Đã lưu cấu hình lớp bồi dưỡng {ch.get_loai_display()}.',
                             **bd.cau_hinh_dict(ch)})
    except bd.BoiDuongError as exc:
        return _loi(exc)
    return Response(bd.cau_hinh_dict(ch))


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def canh_bao(request):
    return Response(bd.canh_bao())


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def dang_ky_list(request):
    p = request.query_params
    loai = p.get('loai') or 'CDR_TH'
    if loai not in dict(LOAI_BD):
        return _loi('Loại lớp không hợp lệ.')
    qs = DangKyBoiDuong.objects.filter(loai=loai).select_related('dot')
    # Đếm theo trạng thái; đăng ký còn hiệu lực đang nằm trong đợt phân lớp tính riêng ở "Đang phân lớp"
    trong_dot = Q(trang_thai__in=DangKyBoiDuong.CON_HIEU_LUC, dot__isnull=False)
    dem = {r['trang_thai']: r['n'] for r in qs.exclude(trong_dot).values('trang_thai').annotate(n=Count('id'))}
    dem['DANG_PHAN_LOP'] = qs.filter(trong_dot).count()
    dem['CHO_XEP'] = sum(dem.get(k, 0) for k in DangKyBoiDuong.CON_HIEU_LUC)
    tt = p.get('trang_thai') or 'CHO_XEP'
    if tt == 'CHO_XEP':
        qs = qs.filter(trang_thai__in=DangKyBoiDuong.CON_HIEU_LUC, dot__isnull=True)
    elif tt == 'DANG_PHAN_LOP':
        qs = qs.filter(trang_thai__in=DangKyBoiDuong.CON_HIEU_LUC, dot__isnull=False)
    elif tt in DangKyBoiDuong.TrangThai.values:
        qs = qs.filter(trang_thai=tt)
        if tt in DangKyBoiDuong.CON_HIEU_LUC:
            qs = qs.filter(dot__isnull=True)
    if p.get('hinh_thuc'):
        qs = qs.filter(hinh_thuc=p['hinh_thuc'])
    # Bảo lưu từ đợt trước (khai trên form, không nộp học phí) / phải nộp học phí
    bao_luu = DangKyBoiDuong.objects.filter(loai=loai).exclude(bao_luu_tu='')
    dem['BAO_LUU_TU'] = bao_luu.exclude(trang_thai='HUY').count()
    dem['BAO_LUU_CHO'] = bao_luu.filter(trang_thai='DA_DANG_KY').count()
    if p.get('bao_luu') == '1':
        qs = qs.exclude(bao_luu_tu='')
    elif p.get('bao_luu') == '0':
        qs = qs.filter(bao_luu_tu='')
    q = ' '.join((p.get('q') or '').split())[:100]
    if q:
        f = Q(ma_sv__icontains=q) | Q(ho_ten__icontains=q) | Q(lop__icontains=q) | Q(sdt__icontains=q)
        code = q.upper()
        if code[:2] in ('TH', 'NN', 'TA') and code[2:].isdigit():
            f |= Q(pk=int(code[2:]))
        qs = qs.filter(f)
    cfg = bd._cfg()
    rows = [bd.dang_ky_dict(dk, cfg) for dk in qs.order_by('trang_thai', 'hinh_thuc', 'ngay_dang_ky', 'id')[:2000]]
    return Response({'cau_hinh': bd.cau_hinh_dict(cfg[loai]), 'dem': dem, 'rows': rows, 'trang_thai': tt,
                     'canh_bao': next(x for x in bd.canh_bao() if x['loai'] == loai),
                     'tai_khoan': bd.tai_khoan_dict()})


@api_view(['GET', 'PATCH'])
@permission_classes([CanBoTrungTam])
def tai_khoan(request):
    """Tài khoản nhận học phí của Trung tâm (khác tài khoản nhận lệ phí thi của Nhà trường)."""
    if request.method == 'PATCH':
        try:
            tk = bd.cap_nhat_tai_khoan(request.data, _ten(request))
        except bd.BoiDuongError as exc:
            return _loi(exc)
        return Response({'message': 'Đã lưu tài khoản nhận học phí.', **bd.tai_khoan_dict(tk)})
    return Response(bd.tai_khoan_dict())


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sao_ke_xem_truoc(request):
    f = request.FILES.get('file')
    if not f:
        return _loi('Chưa chọn file sao kê.')
    try:
        return Response(bd.xem_truoc_sao_ke(f))      # nhận cả .csv, kiểm tra loại file trong thanh_toan.doc_sao_ke
    except (bd.BoiDuongError, ValueError) as exc:
        return _loi(exc)


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sao_ke_xac_nhan(request):
    gds = request.data.get('giao_dich')
    if not isinstance(gds, list):
        return _loi('Thiếu danh sách giao dịch.')
    dem = bd.xac_nhan_sao_ke(gds, _ten(request))
    return Response({'message': f'Đã xác nhận {dem["KHOP"]} đăng ký đã nộp học phí. Chuyển thiếu: {dem["THIEU_TIEN"]}; '
                                f'đã nộp từ trước: {dem["DA_NOP"]}; giao dịch đã ghi nhận trước đó: {dem["TRUNG"]}.',
                     'dem': dem})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def them_dang_ky(request):
    """Cán bộ nhập hộ đăng ký (sinh viên đăng ký trực tiếp tại Trung tâm). Gateway điền họ tên, lớp từ hồ sơ sinh viên."""
    try:
        dk = bd.can_bo_them(request.data)
    except bd.BoiDuongError as exc:
        return _loi(exc)
    return Response({'message': f'Đã thêm đăng ký {dk.ma_dang_ky} – {dk.ho_ten} ({dk.ma_sv}).', **bd.dang_ky_dict(dk)},
                    status=201)


@api_view(['DELETE'])
@permission_classes([CanBoTrungTam])
def xoa_dang_ky(request, dk_id):
    """Xoá hẳn một đăng ký nhập nhầm (dùng cho lệnh dọn dữ liệu demo). Không xoá đăng ký đang nằm trong đợt phân lớp;
    nghiệp vụ thường ngày dùng trạng thái "Đã hủy" để giữ lịch sử."""
    dk = get_object_or_404(DangKyBoiDuong, pk=dk_id)
    if dk.dot_id:
        return _loi(f'{dk.ma_dang_ky} đang trong đợt phân lớp "{dk.dot.name}" – xoá hoặc kết thúc đợt đó trước.')
    dk.delete()
    return Response(status=204)


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat_cho_xep(request):
    loai = request.query_params.get('loai') or 'CDR_TH'
    try:
        data = bd.xuat_cho_xep(loai)
    except bd.BoiDuongError as exc:
        return _loi(exc)
    resp = HttpResponse(data, content_type=XLSX)
    resp['Content-Disposition'] = f'attachment; filename="ChoXepLop_{loai}.xlsx"'
    return resp


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def doi_soat_xem_truoc(request):
    try:
        return Response(bd.xem_truoc_doi_soat(request.data.get('loai') or 'CDR_TH', _file(request)))
    except (bd.BoiDuongError, ValueError) as exc:
        return _loi(exc)


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def doi_trang_thai(request):
    try:
        ok, bo_qua = bd.doi_trang_thai(_ids(request.data), request.data.get('trang_thai'), _ten(request),
                                       (request.data.get('ly_do') or '').strip())
    except bd.BoiDuongError as exc:
        return _loi(exc)
    ten = dict(DangKyBoiDuong.TrangThai.choices).get(request.data.get('trang_thai'), '')
    msg = f'Đã chuyển {ok} đăng ký sang "{ten}".'
    if bo_qua:
        msg += f' Bỏ qua {len(bo_qua)}: ' + ', '.join(bo_qua[:10]) + ('…' if len(bo_qua) > 10 else '')
    return Response({'message': msg, 'ok': ok, 'bo_qua': bo_qua})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def tao_dot_phan_lop(request):
    d = request.data
    hinh_thuc = d.get('hinh_thuc')
    if isinstance(hinh_thuc, str):
        hinh_thuc = [x for x in hinh_thuc.split(',') if x]
    try:
        start, end = _dt(d.get('start_at')), _dt(d.get('end_at'))
        if start and end and end <= start:
            raise ValueError('Thời gian đóng phải sau thời gian mở đăng ký.')
        c, n, nhom = bd.tao_dot_phan_lop(d.get('loai') or 'CDR_TH', {
            'ten': d.get('ten'), 'hinh_thuc': hinh_thuc, 'ids': _ids(d), 'start_at': start, 'end_at': end,
            'semester': d.get('semester'), 'academic_year': d.get('academic_year')}, _ten(request))
    except (bd.BoiDuongError, ValueError) as exc:
        return _loi(exc)
    return Response({'id': c.id, 'message': f'Đã tạo đợt phân lớp "{c.name}" với {n} sinh viên và {len(nhom)} nhóm '
                                           f'dự phòng ({", ".join(nhom)}). Mở từng nhóm, thêm lịch học và chọn '
                                           'Hoạt động rồi mở đăng ký cho sinh viên chọn nhóm.'}, status=201)


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def ket_thuc_phan_lop(request, campaign_id):
    get_object_or_404(Campaign, pk=campaign_id)
    try:
        xep, bao_luu = bd.ket_thuc_phan_lop(campaign_id, _ten(request))
    except bd.BoiDuongError as exc:
        return _loi(exc)
    return Response({'message': f'Đã kết thúc phân lớp: {xep} sinh viên đã xếp lớp; {bao_luu} sinh viên chưa có lớp '
                                'chuyển sang Bảo lưu học phí và trở lại danh sách chờ.', 'xep': xep, 'bao_luu': bao_luu})


# ====================================================================== SINH VIÊN (qua Gateway)
@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def sv_tong_quan(request, ma_sv):
    regs = DangKyBoiDuong.objects.filter(ma_sv=ma_sv).select_related('dot').order_by('-ngay_dang_ky', '-id')
    cfg, tk = bd._cfg(), bd.TaiKhoanHocPhi.lay()
    ds = []
    for dk in regs[:30]:
        d = bd.dang_ky_dict(dk, cfg)
        d['qr'] = bd.qr_cho(dk, tk, cfg)
        ds.append(d)
    return Response({'cau_hinh': [bd.cau_hinh_dict(ch) for ch in cfg.values()], 'dang_ky': ds,
                     'tai_khoan': bd.tai_khoan_dict(tk)})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sv_dang_ky(request, ma_sv):
    try:
        dk = bd.sinh_vien_dang_ky(ma_sv, request.data)
    except bd.BoiDuongError as exc:
        return _loi(exc)
    them = ('Trung tâm sẽ kiểm tra và xác nhận bảo lưu.' if dk.bao_luu_tu
            else 'Quét mã QR bên dưới để nộp học phí.')
    return Response({'message': f'Đã ghi nhận đăng ký {dk.get_loai_display()} – mã đăng ký {dk.ma_dang_ky}. {them}',
                     **bd.dang_ky_dict(dk)}, status=201)


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sv_huy(request, ma_sv, dk_id):
    try:
        dk = bd.sinh_vien_huy(ma_sv, dk_id)
    except bd.BoiDuongError as exc:
        return _loi(exc)
    return Response({'message': f'Đã hủy đăng ký {dk.ma_dang_ky}.'})
