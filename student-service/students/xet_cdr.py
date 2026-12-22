"""
Danh sách CĐR Trung tâm cung cấp cho Phòng Đào tạo (khảo sát E1, E2, E3; trao đổi 08/12/2026).

Phòng Đào tạo QUYẾT ĐỊNH giao ĐA/KL và công nhận tốt nghiệp trên hệ thống của họ; Trung tâm chỉ cung cấp
danh sách tình trạng CĐR theo đề nghị (mốc + ngày xét + khóa / khoa / ngành).
- Cán bộ Trung tâm lập danh sách, rà soát trực tiếp, CHỐT = lưu đúng bản đã gửi (KetQuaXetCDR) – sau chốt chỉ xem.
  Kết quả ĐẠT trong danh sách mốc ĐA/KL đã chốt được bộ xét CĐR giữ đến khi tốt nghiệp.
- Phòng Đào tạo, khoa, CVHT, CTCT-SV: chỉ xem / tải các danh sách ĐÃ CHỐT (không thấy bản đang lập).
- MỞ KHÓA: chỉ Quản trị hệ thống, bắt buộc lý do + người duyệt; mọi thao tác ghi lịch sử.
"""
import re

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from . import cdr_engine
from .authentication import HumgAccessPolicy, pham_vi
from .models import DotXetCDR, KetQuaXetCDR, LichSuDotXet, SinhVien

GHI_DOT = HumgAccessPolicy                  # ghi: admin, staff (cán bộ Trung tâm), service; các vai trò khác chỉ đọc
TRUNG_TAM = ('admin', 'staff', 'service')   # thấy cả danh sách đang lập
MO_KHOA_ROLES = ('admin', 'service')

# Các trường lưu trong bản chụp (đủ hiển thị + xuất Excel + giữ kết quả tại mốc)
TRUONG_CHUP = (
    'id', 'ma_sv', 'ho_ten', 'lop', 'khoa_id', 'ten_khoa', 'ten_nganh', 'khoa_hoc', 'chuong_trinh', 'he_dao_tao',
    'email_truong', 'tieu_chi', 'quy_dinh_ap_dung', 'moc', 'moc_cdr', 'moc_ten', 'ngay_xet', 'bac_yeu_cau_ngoai_ngu',
    'trang_thai_nn', 'trang_thai_nn_label', 'nguon_nn', 'han_nn', 'hinh_thuc_nn', 'qd_nn', 'bao_luu_nn',
    'giu_ket_qua_moc_nn', 'cc_nn_cho_duyet',
    'trang_thai_th', 'trang_thai_th_label', 'nguon_th', 'han_th', 'hinh_thuc_th', 'qd_th', 'bao_luu_th',
    'giu_ket_qua_moc_th', 'cc_th_cho_duyet', 'yeu_cau_tin_hoc',
    'ho_so_cho', 'dat_nn', 'dat_th', 'dat_chuan_dau_ra', 'nhom', 'nam_thu', 'nam_cuoi', 'muc_do', 'ly_do_nguy_co',
    'nhom_nn', 'nhom_th', 'ly_do_nn', 'ly_do_th',
)


def dat_theo_mon(r, mon):
    """Đạt chuẩn của đợt: đợt CĐR Ngoại ngữ xét NN, đợt CĐR Tin học xét TH (đợt cũ chưa tách: cả hai)."""
    if mon == 'NN':
        return bool(r.get('dat_nn'))
    if mon == 'TH':
        return bool(r.get('dat_th'))
    return bool(r.get('dat_nn')) and bool(r.get('dat_th'))


def _nguoi(request):
    u = getattr(request, 'user', None)
    return getattr(u, 'username', '') or '', getattr(u, 'role', '') or ''


def _la_trung_tam(request):
    return _nguoi(request)[1] in TRUNG_TAM


CHUA_GUI = 'Danh sách này Trung tâm chưa chốt gửi.'


def _chuan_hoa_khoa(text):
    return ', '.join(f'K{n}' for n in dict.fromkeys(re.findall(r'\d+', text or '')))


class LichSuSerializer(serializers.ModelSerializer):
    ten_hanh_dong = serializers.CharField(source='get_hanh_dong_display', read_only=True)

    class Meta:
        model = LichSuDotXet
        fields = ['id', 'hanh_dong', 'ten_hanh_dong', 'nguoi', 'vai_tro', 'luc', 'ly_do', 'nguoi_duyet', 'so_sv', 'so_dat']


class DotXetSerializer(serializers.ModelSerializer):
    ten_loai_moc = serializers.CharField(source='get_loai_moc_display', read_only=True)
    ten_trang_thai = serializers.CharField(source='get_trang_thai_display', read_only=True)
    ten_khoa = serializers.CharField(source='khoa.ten_khoa', read_only=True, default='')
    ten_nganh = serializers.CharField(source='nganh.ten_nganh', read_only=True, default='')
    ten_mon = serializers.SerializerMethodField()

    class Meta:
        model = DotXetCDR
        fields = ['id', 'ten', 'mon', 'ten_mon', 'loai_moc', 'ten_loai_moc', 'ngay_xet', 'khoa_hoc', 'khoa', 'ten_khoa', 'nganh',
                  'ten_nganh', 'chuong_trinh', 'lop', 'can_cu', 'ghi_chu', 'trang_thai', 'ten_trang_thai',
                  'nguoi_tao', 'tao_luc', 'nguoi_chot', 'chot_luc', 'so_sv', 'so_dat']
        read_only_fields = ['trang_thai', 'nguoi_tao', 'tao_luc', 'nguoi_chot', 'chot_luc', 'so_sv', 'so_dat']

    def get_ten_mon(self, obj):
        return obj.get_mon_display() if obj.mon else 'Cả hai chuẩn (đợt cũ)'

    def validate(self, attrs):
        if self.instance is None and attrs.get('mon') not in ('NN', 'TH'):
            raise serializers.ValidationError({'mon': 'Chọn chuẩn xét: CĐR Ngoại ngữ hoặc CĐR Tin học.'})
        return attrs

    def validate_ten(self, value):
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError('Nhập tên đợt.')
        return value

    def validate_khoa_hoc(self, value):
        return _chuan_hoa_khoa(value)

    def validate_lop(self, value):
        return (value or '').strip()


def _sinh_vien_cua_dot(dot, user=None):
    qs = SinhVien.objects.select_related('khoa', 'nganh').all()
    khoas = dot.danh_sach_khoa()
    if khoas:
        qs = qs.filter(khoa_hoc__in=khoas)
    if dot.khoa_id:
        qs = qs.filter(khoa_id=dot.khoa_id)
    if dot.nganh_id:
        qs = qs.filter(nganh_id=dot.nganh_id)
    if dot.chuong_trinh:
        qs = qs.filter(chuong_trinh=dot.chuong_trinh)
    if dot.lop:
        qs = qs.filter(lop__iexact=dot.lop)
    if user is not None:
        pv = pham_vi(user)
        if 'khoa_id' in pv:
            qs = qs.filter(khoa_id=pv['khoa_id'])
        if 'lops' in pv:
            qs = qs.filter(lop__in=pv['lops'] or ['__none__'])
    return qs.order_by('khoa_hoc', 'lop', 'ma_sv')


def ra_soat(dot, user=None, moi=False):
    """Tính trực tiếp (đợt chưa chốt): mốc + ngày xét của đợt. moi=True: tải lại dữ liệu thi, chứng chỉ (lúc chốt)."""
    if moi:
        cdr_engine.clear_cache()
    return cdr_engine.evaluate_queryset(_sinh_vien_cua_dot(dot, user), today=dot.ngay_xet, moc=dot.loai_moc, strict=moi)


def _rows_chot(dot, user=None):
    qs = dot.ket_qua.all()
    pv = pham_vi(user) if user is not None else {}
    if 'khoa_id' in pv:
        qs = qs.filter(khoa_id=pv['khoa_id'])
    if 'lops' in pv:
        qs = qs.filter(lop__in=pv['lops'] or ['__none__'])
    return [dict(kq.du_lieu or {}, ma_sv=kq.ma_sv, ho_ten=kq.ho_ten) for kq in qs]


def _chi_tiet(dot):
    data = DotXetSerializer(dot).data
    data['lich_su'] = LichSuSerializer(dot.lich_su.all()[:50], many=True).data
    return data


@api_view(['GET', 'POST'])
@permission_classes([GHI_DOT])
def dot_xet_list(request):
    if request.method == 'GET':
        qs = DotXetCDR.objects.select_related('khoa', 'nganh').all()
        if request.GET.get('loai_moc'):
            qs = qs.filter(loai_moc=request.GET['loai_moc'])
        if request.GET.get('trang_thai'):
            qs = qs.filter(trang_thai=request.GET['trang_thai'])
        if request.GET.get('mon'):
            qs = qs.filter(mon=request.GET['mon'].upper())
        if not _la_trung_tam(request):
            qs = qs.filter(trang_thai=DotXetCDR.DA_CHOT)       # ngoài Trung tâm chỉ thấy danh sách đã gửi
        return Response({'count': qs.count(), 'results': DotXetSerializer(qs, many=True).data})
    ser = DotXetSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    nguoi, vai_tro = _nguoi(request)
    dot = ser.save(nguoi_tao=nguoi)
    LichSuDotXet.objects.create(dot=dot, hanh_dong='TAO', nguoi=nguoi, vai_tro=vai_tro)
    return Response(_chi_tiet(dot), status=201)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([GHI_DOT])
def dot_xet_detail(request, pk):
    dot = DotXetCDR.objects.select_related('khoa', 'nganh').filter(pk=pk).first()
    if not dot or (dot.trang_thai != DotXetCDR.DA_CHOT and not _la_trung_tam(request)):
        return Response({'error': CHUA_GUI if dot else 'Không tìm thấy danh sách.'}, status=404)
    if request.method == 'GET':
        return Response(_chi_tiet(dot))
    if dot.trang_thai == DotXetCDR.DA_CHOT:
        return Response({'error': 'Danh sách đã chốt gửi – chỉ xem. Mở khóa (có lý do, người duyệt) trước khi sửa.'}, status=400)
    nguoi, vai_tro = _nguoi(request)
    if request.method == 'DELETE':
        if dot.ket_qua.exists() or dot.lich_su.filter(hanh_dong='CHOT').exists():
            return Response({'error': 'Danh sách đã từng chốt gửi nên không xoá được (giữ lịch sử).'}, status=400)
        dot.delete()
        return Response(status=204)
    ser = DotXetSerializer(dot, data=request.data, partial=True)
    ser.is_valid(raise_exception=True)
    dot = ser.save()
    LichSuDotXet.objects.create(dot=dot, hanh_dong='SUA', nguoi=nguoi, vai_tro=vai_tro)
    return Response(_chi_tiet(dot))


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def dot_xet_ket_qua(request, pk):
    """Danh sách rà soát của đợt: đã chốt -> bản chụp; chưa chốt -> tính trực tiếp. ?trang_thai=du|chua, ?search="""
    dot = DotXetCDR.objects.select_related('khoa', 'nganh').filter(pk=pk).first()
    if not dot or (dot.trang_thai != DotXetCDR.DA_CHOT and not _la_trung_tam(request)):
        return Response({'error': CHUA_GUI if dot else 'Không tìm thấy danh sách.'}, status=404)
    canh_bao_nguon = []
    if dot.trang_thai == DotXetCDR.DA_CHOT:
        rows, nguon = _rows_chot(dot, request.user), 'chot'
    else:
        rows, nguon = ra_soat(dot, request.user), 'truc_tiep'
        canh_bao_nguon = cdr_engine.kiem_tra_nguon()
    for r in rows:
        r['dat_dot'] = dat_theo_mon(r, dot.mon)          # kết luận của đợt: chỉ chuẩn mà đợt xét
    du = sum(1 for r in rows if r['dat_dot'])
    tong = len(rows)
    q = (request.GET.get('search') or '').strip().lower()
    if q:
        rows = [r for r in rows if q in str(r.get('ma_sv', '')).lower() or q in str(r.get('ho_ten', '')).lower()
                or q in str(r.get('lop') or '').lower()]
    tt = request.GET.get('trang_thai')
    if tt == 'du':
        rows = [r for r in rows if r['dat_dot']]
    elif tt == 'chua':
        rows = [r for r in rows if not r['dat_dot']]
    return Response({'dot': DotXetSerializer(dot).data, 'nguon': nguon, 'tong': tong, 'du': du, 'chua': tong - du,
                     'count': len(rows), 'results': rows, 'canh_bao_nguon': canh_bao_nguon})


@api_view(['POST'])
@permission_classes([GHI_DOT])
def dot_xet_chot(request, pk):
    with transaction.atomic():
        dot = DotXetCDR.objects.select_for_update().filter(pk=pk).first()
        if not dot:
            return Response({'error': 'Không tìm thấy danh sách.'}, status=404)
        if dot.trang_thai == DotXetCDR.DA_CHOT:
            return Response({'error': 'Danh sách đã chốt.'}, status=400)
        try:
            rows = ra_soat(dot, moi=True)
        except cdr_engine.NguonDuLieuLoi as exc:
            return Response({'error': f'Chưa chốt được: {exc} không phản hồi nên danh sách sẽ thiếu kết quả. '
                                      'Kiểm tra service rồi bấm chốt lại.'}, status=503)
        if not rows:
            return Response({'error': 'Danh sách không có sinh viên nào – kiểm tra khóa / khoa / ngành / lớp.'}, status=400)
        dot.ket_qua.all().delete()
        KetQuaXetCDR.objects.bulk_create([KetQuaXetCDR(
            dot=dot, sinh_vien_id=r['id'], ma_sv=r['ma_sv'], ho_ten=r.get('ho_ten') or '', lop=r.get('lop') or '',
            khoa_id=r.get('khoa_id'), dat_nn=r['dat_nn'], dat_th=r['dat_th'], dat_cdr=r['dat_chuan_dau_ra'],
            du_lieu={k: r.get(k) for k in TRUONG_CHUP}) for r in rows], batch_size=500)
        nguoi, vai_tro = _nguoi(request)
        dot.trang_thai = DotXetCDR.DA_CHOT
        dot.nguoi_chot, dot.chot_luc = nguoi, timezone.now()
        dot.so_sv = len(rows)
        dot.so_dat = sum(1 for r in rows if dat_theo_mon(r, dot.mon))
        dot.save()
        LichSuDotXet.objects.create(dot=dot, hanh_dong='CHOT', nguoi=nguoi, vai_tro=vai_tro,
                                    so_sv=dot.so_sv, so_dat=dot.so_dat)
    cdr_engine.clear_cache()
    return Response(_chi_tiet(dot))


@api_view(['POST'])
@permission_classes([GHI_DOT])
def dot_xet_mo_khoa(request, pk):
    nguoi, vai_tro = _nguoi(request)
    if vai_tro not in MO_KHOA_ROLES:
        return Response({'error': 'Chỉ Quản trị hệ thống được mở khóa danh sách đã gửi.'}, status=403)
    ly_do = (request.data.get('ly_do') or '').strip()
    nguoi_duyet = (request.data.get('nguoi_duyet') or '').strip()
    if not ly_do or not nguoi_duyet:
        return Response({'error': 'Mở khóa phải ghi lý do và người duyệt.'}, status=400)
    with transaction.atomic():
        dot = DotXetCDR.objects.select_for_update().filter(pk=pk).first()
        if not dot:
            return Response({'error': 'Không tìm thấy danh sách.'}, status=404)
        if dot.trang_thai != DotXetCDR.DA_CHOT:
            return Response({'error': 'Danh sách chưa chốt.'}, status=400)
        dot.trang_thai = DotXetCDR.DANG_MO
        dot.save(update_fields=['trang_thai'])
        LichSuDotXet.objects.create(dot=dot, hanh_dong='MO_KHOA', nguoi=nguoi, vai_tro=vai_tro, ly_do=ly_do,
                                    nguoi_duyet=nguoi_duyet, so_sv=dot.so_sv, so_dat=dot.so_dat)
    cdr_engine.clear_cache()
    return Response(_chi_tiet(dot))


@api_view(['POST'])
@permission_classes([GHI_DOT])
def cdr_lam_moi(request):
    """Bỏ dữ liệu thi / chứng chỉ lưu tạm của bộ xét CĐR. Gateway gọi ngay sau khi nhập file kết quả, để Tổng quan
    sinh viên, phân loại, đợt rà soát thấy kết quả mới luôn (không phải chờ hết 30–60 giây lưu tạm)."""
    cdr_engine.clear_cache()
    return Response({'ok': True})
