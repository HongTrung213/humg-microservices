from rest_framework import serializers, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated  # noqa: F401
from .authentication import HumgAccessPolicy, pham_vi, service_headers  # noqa: F401
from . import cdr_engine
from rest_framework.response import Response
import pandas as pd

from .models import (HocKy, Khoa, KhoaHoc, NganhDaoTao, SinhVien, TieuChiCDR, CauHinhCanhBao, GhiChuTuVan,
                     CHUONG_TRINH_CHOICES)
from .serializers import (HocKySerializer, KhoaHocSerializer, KhoaSerializer, NganhDaoTaoSerializer,
                          SinhVienSerializer)
from .utils.import_utils import (
    read_excel_with_smart_header,
    ensure_student,
    clean_excel_val,
    extract_mssv,
    normalize_key,
)


class KhoaViewSet(viewsets.ModelViewSet):
    queryset = Khoa.objects.all()
    serializer_class = KhoaSerializer


class KhoaHocViewSet(viewsets.ModelViewSet):
    """Danh mục khóa học. ?dang_dao_tao=1: chỉ các khóa đang đào tạo. Mỗi khóa kèm số sinh viên đang có."""
    queryset = KhoaHoc.objects.all()
    serializer_class = KhoaHocSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get('dang_dao_tao') in ('1', 'true'):
            qs = qs.filter(is_active=True)
        return qs

    def list(self, request, *args, **kwargs):
        from django.db.models import Count
        data = self.get_serializer(self.get_queryset(), many=True).data
        dem = dict(SinhVien.objects.values_list('khoa_hoc').annotate(n=Count('id')))
        for d in data:
            d['so_sinh_vien'] = dem.get(d['ma'], 0)
        return Response(data)

    def destroy(self, request, *args, **kwargs):
        obj = self.get_object()
        n = SinhVien.objects.filter(khoa_hoc=obj.ma).count()
        if n:
            return Response({'detail': f'Còn {n} sinh viên thuộc {obj.ma}. Hãy chuyển sang "Đã ra trường" thay vì xoá.'},
                            status=400)
        return super().destroy(request, *args, **kwargs)


class HocKyViewSet(viewsets.ModelViewSet):
    """Danh mục học kỳ. ?hien_tai=1: học kỳ hiện tại (theo ngày bắt đầu – kết thúc, thiếu ngày thì theo tháng)."""
    queryset = HocKy.objects.all()
    serializer_class = HocKySerializer
    THU_TU = {'HK1': 0, 'HK2': 1, 'HE': 2}

    def list(self, request, *args, **kwargs):
        rows = sorted(self.get_queryset(), key=lambda h: (h.nam_hoc, self.THU_TU.get(h.loai, 9)), reverse=True)
        hien_tai = hoc_ky_hien_tai(rows)
        data = self.get_serializer(rows, many=True).data
        for d in data:
            d['hien_tai'] = bool(hien_tai and d['id'] == hien_tai.id)
        if request.query_params.get('hien_tai') in ('1', 'true'):
            data = [d for d in data if d['hien_tai']]
        return Response(data)


def hoc_ky_hien_tai(rows, today=None):
    from django.utils import timezone
    today = today or timezone.localdate()
    for h in rows:
        if h.ngay_bat_dau and h.ngay_ket_thuc and h.ngay_bat_dau <= today <= h.ngay_ket_thuc:
            return h
    # Thiếu ngày: tháng 8–12 là HK1 của năm học bắt đầu năm nay; 1–5 là HK2; 6–7 là học kỳ hè.
    y, m = today.year, today.month
    nam, loai = (f'{y}-{y + 1}', 'HK1') if m >= 8 else (f'{y - 1}-{y}', 'HK2' if m <= 5 else 'HE')
    return next((h for h in rows if h.nam_hoc == nam and h.loai == loai and not (h.ngay_bat_dau and h.ngay_ket_thuc)),
                None)


class NganhDaoTaoViewSet(viewsets.ModelViewSet):
    queryset = NganhDaoTao.objects.all()
    serializer_class = NganhDaoTaoSerializer


class SinhVienViewSet(viewsets.ModelViewSet):
    """
    FIX BUG #9: Filter theo query params.
    Hỗ trợ: ?ma_sv=, ?khoa=, ?nganh=, ?khoa_hoc=, ?search=
    """
    # ✅ Cần queryset cho DRF router
    queryset = SinhVien.objects.all()
    serializer_class = SinhVienSerializer

    @action(detail=False, methods=['get'], url_path='pham-vi-ids')
    def pham_vi_ids(self, request):
        """Danh sách id sinh viên trong phạm vi của người gọi (các service khác dùng để lọc theo khoa / lớp)."""
        ids = list(_ap_dung_pham_vi(SinhVien.objects.all(), request.user).values_list('id', flat=True))
        return Response({'ids': ids, 'tong': len(ids)})

    def get_queryset(self):
        qs = _ap_dung_pham_vi(SinhVien.objects.select_related('khoa', 'nganh').all(), self.request.user)

        ma_sv = self.request.query_params.get('ma_sv')
        if ma_sv:
            qs = qs.filter(ma_sv=ma_sv.strip())
        ids = self.request.query_params.get('ids')
        if ids:
            qs = qs.filter(id__in=[int(x) for x in ids.split(',') if x.strip().isdigit()])

        ma_sv_like = self.request.query_params.get('ma_sv__icontains')
        if ma_sv_like:
            qs = qs.filter(ma_sv__icontains=ma_sv_like.strip())

        khoa_id = self.request.query_params.get('khoa')
        if khoa_id:
            qs = qs.filter(khoa_id=khoa_id)

        nganh_id = self.request.query_params.get('nganh')
        if nganh_id:
            qs = qs.filter(nganh_id=nganh_id)

        khoa_hoc = self.request.query_params.get('khoa_hoc')
        if khoa_hoc:
            qs = qs.filter(khoa_hoc=khoa_hoc.strip())

        lop = self.request.query_params.get('lop')
        if lop:
            qs = qs.filter(lop__icontains=lop.strip())

        search = self.request.query_params.get('search')
        if search:
            from django.db.models import Q
            search = search.strip()
            qs = qs.filter(
                Q(ma_sv__icontains=search) |
                Q(ho_ten__icontains=search) |
                Q(email_truong__icontains=search)
            )

        return qs.order_by('ma_sv')


CT_MAP = {'daitra': 'DAI_TRA', 'chuan': 'DAI_TRA', 'clc': 'CLC', 'chatluongcao': 'CLC', 'tientien': 'TIEN_TIEN'}
HE_MAP = {'chinhquy': 'CHINH_QUY', 'cq': 'CHINH_QUY', 'vlvh': 'VLVH', 'vualamvuahoc': 'VLVH',
          'vb2': 'VB2', 'vanbang2': 'VB2', 'lienthong': 'LIEN_THONG'}


def _cap_nhat_truong_them(sv, row):
    """Cột tùy chọn của mẫu import: Chương trình, Hệ đào tạo, Ngày sinh, Giới tính, Miễn CĐR."""
    changed = []
    ct = normalize_key(clean_excel_val(row.get('chuongtrinh')) or '')
    if ct in CT_MAP and sv.chuong_trinh != CT_MAP[ct]:
        sv.chuong_trinh = CT_MAP[ct]; changed.append('chuong_trinh')
    he = normalize_key(clean_excel_val(row.get('hedaotao')) or '')
    if he in HE_MAP and sv.he_dao_tao != HE_MAP[he]:
        sv.he_dao_tao = HE_MAP[he]; changed.append('he_dao_tao')
    ns = row.get('ngaysinh')
    if ns is not None and not sv.ngay_sinh:
        try:
            d = pd.to_datetime(ns, dayfirst=True, errors='coerce')
            if not pd.isna(d):
                sv.ngay_sinh = d.date(); changed.append('ngay_sinh')
        except (ValueError, TypeError):
            pass
    gt = normalize_key(clean_excel_val(row.get('gioitinh')) or '')
    if gt in ('nam', 'nu') and not sv.gioi_tinh:
        sv.gioi_tinh = 'Nam' if gt == 'nam' else 'Nữ'; changed.append('gioi_tinh')
    mien = normalize_key(clean_excel_val(row.get('miencdr')) or '')
    if mien:
        sv.mien_ngoai_ngu = sv.mien_ngoai_ngu or mien in ('nn', 'ngoaingu', 'cahai', 'ca2')
        sv.mien_tin_hoc = sv.mien_tin_hoc or mien in ('th', 'cntt', 'tinhoc', 'cahai', 'ca2')
        changed += ['mien_ngoai_ngu', 'mien_tin_hoc']
    if changed:
        sv.save(update_fields=list(set(changed)))


@api_view(['POST'])
@permission_classes([HumgAccessPolicy])
def import_students(request):
    """Import danh sách sinh viên từ file Excel."""
    if 'file' not in request.FILES:
        return Response({'error': 'Vui lòng chọn file Excel'}, status=400)

    excel_file = request.FILES['file']
    sheet_name = (request.data.get('sheet_name') or '').strip() or 0
    try:
        df = read_excel_with_smart_header(excel_file, sheet_name=sheet_name)
    except ValueError as e:
        if sheet_name != 0:
            return Response({'error': f'Không có sheet "{sheet_name}" trong file'}, status=400)
        return Response({'error': f'Không đọc được file: {str(e)}'}, status=400)
    except Exception as e:
        return Response({'error': f'Không đọc được file: {str(e)}'}, status=400)
    if 'mssv' not in df.columns:
        return Response({'error': 'Không tìm thấy cột Mã sinh viên / MSSV / MSV trong file'}, status=400)

    created_count = 0
    updated_count = 0
    errors = []

    for idx, row in df.iterrows():
        mssv = extract_mssv(
            row.get('mssv') or row.get('msv') or row.get('masv') or row.get('masinhvien') or ''
        )
        co_ten = any(clean_excel_val(row.get(k)) for k in ('hoten', 'hovaten', 'hodem', 'ten'))
        if not mssv:
            if co_ten:                      # bỏ qua dòng trống / chữ ký cuối trang
                errors.append(f"Dòng {idx+1}: Thiếu MSSV")
            continue
        if len(mssv) != 10:
            errors.append(f"Dòng {idx+1}: MSSV \"{mssv}\" không hợp lệ (cần 10 chữ số)")
            continue

        ho_ten = clean_excel_val(row.get('hoten')) or clean_excel_val(row.get('hovaten'))
        if ho_ten:
            ho_ten = f"{ho_ten} {clean_excel_val(row.get('tenghep'))}".strip()
        else:
            ho_ten = f"{clean_excel_val(row.get('hodem'))} {clean_excel_val(row.get('ten'))}".strip()
        email = clean_excel_val(row.get('email') or row.get('emailtruong') or '')
        lop = clean_excel_val(row.get('lop') or row.get('lopsinhhoat') or '')
        phone = clean_excel_val(row.get('sdt') or row.get('sodienthoai') or '')
        ten_nganh = clean_excel_val(row.get('nganh') or row.get('tennganh') or '')
        ma_lop = clean_excel_val(row.get('malop') or '')

        existed = SinhVien.objects.filter(ma_sv=mssv).exists()

        sv = ensure_student(
            mssv=mssv, ho_ten=ho_ten, lop=lop, email=email,
            phone=phone, ten_nganh=ten_nganh, ma_lop=ma_lop,
        )
        if sv:
            _cap_nhat_truong_them(sv, row)

        if sv:
            if existed:
                updated_count += 1
            else:
                created_count += 1
        else:
            errors.append(f"Dòng {idx+1}: Không thể tạo sinh viên")

    return Response({
        'message': 'Import hoàn tất',
        'created': created_count,
        'updated': updated_count,
        'errors': errors[:50],
    })


def _ap_dung_pham_vi(qs, user):
    """Giới hạn dữ liệu theo vai trò (cán bộ khoa: khoa mình; CVHT: lớp phụ trách)."""
    pv = pham_vi(user)
    if 'khoa_id' in pv:
        qs = qs.filter(khoa_id=pv['khoa_id'])
    if 'lops' in pv:
        qs = qs.filter(lop__in=pv['lops'] or ['__none__'])
    return qs


def _loc_sinh_vien(request):
    qs = _ap_dung_pham_vi(SinhVien.objects.select_related('khoa', 'nganh').all(), request.user)
    p = request.GET
    if p.get('khoa_id') or p.get('khoa'):
        qs = qs.filter(khoa_id=p.get('khoa_id') or p.get('khoa'))
    if p.get('nganh_id') or p.get('nganh'):
        qs = qs.filter(nganh_id=p.get('nganh_id') or p.get('nganh'))
    if p.get('khoa_hoc'):
        qs = qs.filter(khoa_hoc=p['khoa_hoc'].strip())
    if p.get('lop'):
        qs = qs.filter(lop__iexact=p['lop'].strip())
    if p.get('chuong_trinh'):
        qs = qs.filter(chuong_trinh=p['chuong_trinh'])
    if p.get('ids'):
        qs = qs.filter(id__in=[int(x) for x in p['ids'].split(',') if x.strip().isdigit()])
    if p.get('search'):
        from django.db.models import Q
        q = p['search'].strip()
        qs = qs.filter(Q(ma_sv__icontains=q) | Q(ho_ten__icontains=q) | Q(lop__icontains=q) | Q(email_truong__icontains=q))
    return qs.order_by('khoa_hoc', 'lop', 'ma_sv')


def _loc_ket_qua(rows, p):
    """?mon=nn|th: nhom, dat_chuan, nguy_co, muc_do xét theo MỘT chuẩn (CĐR Ngoại ngữ / CĐR Tin học xét riêng).
    Không có mon: giữ cách lọc cũ (tương thích)."""
    def truthy(v):
        return str(v).lower() in ('1', 'true', 'yes')
    mon = (p.get('mon') or '').lower()
    hau_to = f'_{mon}' if mon in cdr_engine.MON else ''
    dat_key = f'dat{hau_to}' if hau_to else 'dat_chuan_dau_ra'
    if p.get('dat_chuan') not in (None, ''):
        rows = [r for r in rows if r[dat_key] == truthy(p['dat_chuan'])]
    if p.get('nhom'):
        rows = [r for r in rows if r[f'nhom{hau_to}'] == p['nhom']]
    if p.get('nguy_co') not in (None, ''):
        rows = [r for r in rows if r[f'nguy_co{hau_to}'] == truthy(p['nguy_co'])]
    if p.get('muc_do'):
        rows = [r for r in rows if r[f'muc_do{hau_to}'] == p['muc_do']]
    if p.get('trang_thai_nn'):
        rows = [r for r in rows if r['trang_thai_nn'] == p['trang_thai_nn']]
    if p.get('trang_thai_th'):
        rows = [r for r in rows if r['trang_thai_th'] == p['trang_thai_th']]
    if p.get('nam_cuoi') not in (None, ''):
        rows = [r for r in rows if r['nam_cuoi'] == truthy(p['nam_cuoi'])]
    return rows


def _moc_xet(request):
    """?moc=DA_KL|TOT_NGHIEP (mặc định: mốc kế tiếp của từng SV), ?ngay_xet=YYYY-MM-DD (mặc định hôm nay)."""
    moc = request.GET.get('moc')
    return {'moc': moc if moc in ('DA_KL', 'TOT_NGHIEP') else None,
            'today': cdr_engine.parse_date(request.GET.get('ngay_xet'))}


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def student_cdr_status(request, student_id):
    """Trạng thái CĐR chi tiết của một sinh viên (nguồn đạt, hạn hiệu lực, nguy cơ)."""
    sv = _ap_dung_pham_vi(SinhVien.objects.select_related('nganh', 'khoa'), request.user).filter(id=student_id).first()
    if not sv:
        return Response({'error': 'Sinh viên không tồn tại'}, status=404)
    data = cdr_engine.evaluate_one(sv, **_moc_xet(request))
    data.update({'id': sv.id, 'ma_sv': sv.ma_sv, 'ho_ten': sv.ho_ten, 'da_mien_cdr': sv.da_mien_cdr,
                 'check_dat_ngoai_ngu': data['dat_nn'], 'check_dat_tin_hoc': data['dat_th']})
    return Response(data)


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def bulk_cdr_status(request):
    """
    Trạng thái CĐR nhiều sinh viên – một lần tải dữ liệu thi + chứng chỉ.
    Lọc SV: khoa_id, nganh_id, khoa_hoc, lop, chuong_trinh, ids, search
    Lọc kết quả: dat_chuan, nhom (DAT/CHUA_DAT/CHUA_THI), nguy_co, muc_do, trang_thai_nn, trang_thai_th, nam_cuoi
    """
    rows = cdr_engine.evaluate_queryset(_loc_sinh_vien(request), **_moc_xet(request))
    for r in rows:
        r['khoa'] = r.get('ten_khoa')
        r['check_dat_ngoai_ngu'] = r['dat_nn']
        r['check_dat_tin_hoc'] = r['dat_th']
    rows = _loc_ket_qua(rows, request.GET)
    # canh_bao_nguon: nguồn không phản hồi -> số liệu thiếu, nơi gọi không được gửi cảnh báo dựa trên kết quả này
    return Response({'count': len(rows), 'results': rows, 'canh_bao_nguon': cdr_engine.kiem_tra_nguon()})


def _tong_hop(rows, key_fn):
    """Tổng hợp RIÊNG từng chuẩn: *_nn = CĐR Ngoại ngữ, *_th = CĐR Tin học (các trường gộp cũ giữ để tương thích)."""
    groups = {}
    for r in rows:
        k = key_fn(r) or 'Chưa xác định'
        g = groups.setdefault(k, {'nhom': k, 'tong': 0, 'dat_nn': 0, 'dat_th': 0, 'dat_cdr': 0,
                                  'chua_dat': 0, 'chua_thi': 0, 'nguy_co': 0, 'nam_cuoi_chua_dat': 0,
                                  'chua_dat_nn': 0, 'chua_thi_nn': 0, 'nguy_co_nn': 0, 'nam_cuoi_chua_dat_nn': 0,
                                  'chua_dat_th': 0, 'chua_thi_th': 0, 'nguy_co_th': 0, 'nam_cuoi_chua_dat_th': 0})
        g['tong'] += 1
        g['dat_nn'] += r['dat_nn']
        g['dat_th'] += r['dat_th']
        g['dat_cdr'] += r['dat_chuan_dau_ra']
        g['chua_dat'] += r['nhom'] == 'CHUA_DAT'
        g['chua_thi'] += r['nhom'] == 'CHUA_THI'
        g['nguy_co'] += r['nguy_co']
        g['nam_cuoi_chua_dat'] += r['nam_cuoi'] and not r['dat_chuan_dau_ra']
        for m in cdr_engine.MON:
            g[f'chua_dat_{m}'] += r[f'nhom_{m}'] == 'CHUA_DAT'
            g[f'chua_thi_{m}'] += r[f'nhom_{m}'] == 'CHUA_THI'
            g[f'nguy_co_{m}'] += r[f'nguy_co_{m}']
            g[f'nam_cuoi_chua_dat_{m}'] += r['nam_cuoi'] and not r[f'dat_{m}']
    out = []
    for g in groups.values():
        t = g['tong'] or 1
        g.update(ti_le_nn=round(g['dat_nn'] * 100 / t, 1), ti_le_th=round(g['dat_th'] * 100 / t, 1),
                 ti_le_cdr=round(g['dat_cdr'] * 100 / t, 1))
        out.append(g)
    return sorted(out, key=lambda g: str(g['nhom']))


@api_view(['GET'])
@permission_classes([HumgAccessPolicy])
def cdr_thong_ke(request):
    """Tổng hợp CĐR theo khoa / ngành / lớp / khóa (?nhom_theo=khoa|nganh|lop|khoa_hoc|chuong_trinh)."""
    rows = _loc_ket_qua(cdr_engine.evaluate_queryset(_loc_sinh_vien(request), **_moc_xet(request)), request.GET)
    keys = {
        'khoa': lambda r: r.get('ten_khoa'),
        'nganh': lambda r: r.get('ten_nganh'),
        'lop': lambda r: r.get('lop'),
        'khoa_hoc': lambda r: r.get('khoa_hoc'),
        'chuong_trinh': lambda r: dict(CHUONG_TRINH_CHOICES).get(r.get('chuong_trinh'), r.get('chuong_trinh')),
    }
    nhom_theo = request.GET.get('nhom_theo', 'khoa')
    tong = _tong_hop(rows, lambda r: 'Toàn bộ')
    return Response({
        'nhom_theo': nhom_theo,
        'tong': tong[0] if tong else {'tong': 0},
        'nhom': _tong_hop(rows, keys.get(nhom_theo, keys['khoa'])),
    })


class TieuChiCDRSerializer(serializers.ModelSerializer):
    ten_nganh = serializers.CharField(source='nganh.ten_nganh', read_only=True, default='')

    class Meta:
        model = TieuChiCDR
        fields = '__all__'


class TieuChiCDRViewSet(viewsets.ModelViewSet):
    queryset = TieuChiCDR.objects.select_related('nganh').all()
    serializer_class = TieuChiCDRSerializer
    pagination_class = None


class CauHinhCanhBaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CauHinhCanhBao
        fields = '__all__'


@api_view(['GET', 'PUT', 'PATCH'])
@permission_classes([HumgAccessPolicy])
def cau_hinh_canh_bao(request):
    obj = CauHinhCanhBao.get()
    if request.method == 'GET':
        return Response(CauHinhCanhBaoSerializer(obj).data)
    ser = CauHinhCanhBaoSerializer(obj, data=request.data, partial=True)
    ser.is_valid(raise_exception=True)
    ser.save()
    cdr_engine.clear_cache()
    return Response(ser.data)


class GhiChuTuVanSerializer(serializers.ModelSerializer):
    class Meta:
        model = GhiChuTuVan
        fields = '__all__'
        read_only_fields = ('nguoi_tao', 'vai_tro', 'created_at')


class GhiChuTuVanViewSet(viewsets.ModelViewSet):
    """Ý kiến tư vấn của CVHT / cán bộ khoa / Trung tâm cho sinh viên."""
    serializer_class = GhiChuTuVanSerializer
    write_roles = ('teacher', 'khoa', 'phong_dt', 'ctsv')
    pagination_class = None

    def get_queryset(self):
        qs = GhiChuTuVan.objects.all()
        sv_ids = _ap_dung_pham_vi(SinhVien.objects.all(), self.request.user).values('id')
        qs = qs.filter(sinh_vien_id__in=sv_ids)
        if self.request.GET.get('sinh_vien_id'):
            qs = qs.filter(sinh_vien_id=self.request.GET['sinh_vien_id'])
        if self.request.GET.get('sinh_vien_xem_duoc'):
            qs = qs.filter(sinh_vien_xem_duoc=True)
        return qs

    def perform_create(self, serializer):
        sv = serializer.validated_data['sinh_vien']
        if not _ap_dung_pham_vi(SinhVien.objects.filter(id=sv.id), self.request.user).exists():
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Sinh viên ngoài phạm vi phụ trách.')
        u = self.request.user
        # Tên hiển thị do Gateway gửi kèm; tài khoản thực hiện luôn lấy từ token (không giả mạo được)
        ten = (self.request.data.get('nguoi_tao') or '').strip()
        nguoi_tao = f'{ten} ({u.username})' if ten and ten != u.username else u.username
        serializer.save(nguoi_tao=nguoi_tao[:150], vai_tro=u.role)

    def _chi_cua_minh(self, obj):
        u = self.request.user
        if getattr(u, 'role', '') in ('admin', 'staff', 'service'):
            return
        if not (obj.nguoi_tao == u.username or obj.nguoi_tao.endswith(f'({u.username})')):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Chỉ sửa / xoá được ý kiến tư vấn do chính mình ghi.')

    def perform_update(self, serializer):
        self._chi_cua_minh(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._chi_cua_minh(instance)
        instance.delete()


@api_view(['POST'])
@permission_classes([HumgAccessPolicy])
def ensure_students(request):
    """
    Thêm hàng loạt sinh viên còn thiếu khi import danh sách thi.
    Body: {"students": [{"ma_sv": "2121050001", "ho_ten": "Nguyễn Văn A"}, ...]}
    Trả về {"created": n, "map": {"2121050001": 15, ...}}
    """
    items = request.data.get('students') or []
    if not isinstance(items, list):
        return Response({'error': 'students phải là danh sách'}, status=400)
    result, created = {}, 0
    for item in items[:5000]:
        mssv = extract_mssv((item or {}).get('ma_sv'))
        if not mssv or len(mssv) != 10:
            continue
        existed = SinhVien.objects.filter(ma_sv=mssv).exists()
        sv = ensure_student(mssv=mssv, ho_ten=(item or {}).get('ho_ten') or '')
        if sv:
            result[mssv] = sv.id
            if not existed:
                created += 1
    return Response({'created': created, 'map': result})
