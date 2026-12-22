import mimetypes
import calendar
from datetime import date, timedelta
from urllib.parse import quote

from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (AnhTaiLen, BaiViet, DanhMuc, LuotChiaSe, QuickLink, Slider, TepDinhKem, ThongKeNgay,
                     VanBanQuyChe)
from .serializers import (AnhTaiLenSerializer, BaiVietGonSerializer, BaiVietSerializer, DanhMucSerializer,
                          QuickLinkSerializer, SliderSerializer, TepDinhKemSerializer, VanBanQuyCheSerializer)
from .utils import bo_dau
from .validators import kiem_tra_anh, kiem_tra_tep


class PhanTrangTuyChon(PageNumberPagination):
    """Chỉ phân trang khi có ?page=… (giữ nguyên kiểu trả về danh sách cho các nơi gọi cũ)."""
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100

    def paginate_queryset(self, queryset, request, view=None):
        if 'page' not in request.query_params:
            return None
        return super().paginate_queryset(queryset, request, view)


def _xem_ban_nhap(request):
    """Chỉ cán bộ (trang quản trị CMS) thấy bài chưa xuất bản / hẹn giờ / văn bản đã ẩn. Khách và cổng thông tin
    (Gateway gọi bằng token dịch vụ) chỉ thấy nội dung đang công khai."""
    from .authentication import STAFF_ROLES
    return (getattr(getattr(request, 'user', None), 'role', '') or '') in STAFF_ROLES


def _ten_tai_khoan(request):
    u = getattr(request, 'user', None)
    return '' if getattr(u, 'is_service', False) else (getattr(u, 'username', '') or '')


def _gioi_han(request, mac_dinh=None, toi_da=200):
    try:
        n = int(request.query_params.get('limit') or 0)
    except ValueError:
        n = 0
    n = n or mac_dinh
    return min(n, toi_da) if n else None


def _cong_thong_ke(bai_id, **truong):
    """Cộng dồn lượt xem / chia sẻ / tải theo ngày (an toàn khi nhiều request cùng lúc)."""
    hom_nay = timezone.localdate()
    with transaction.atomic():
        obj, _ = ThongKeNgay.objects.select_for_update().get_or_create(bai_viet_id=bai_id, ngay=hom_nay)
        ThongKeNgay.objects.filter(pk=obj.pk).update(**{k: F(k) + v for k, v in truong.items()})


def _tra_tep(f, ten_goc, inline=False):
    """Trả tệp kèm tên gốc (UTF-8). Chỉ PDF / ảnh được hiển thị trực tiếp; còn lại buộc tải về."""
    if not f or not f.name or not f.storage.exists(f.name):
        raise Http404('Tệp không còn trên máy chủ')
    ctype = mimetypes.guess_type(ten_goc or f.name)[0] or 'application/octet-stream'
    inline = inline and ctype in ('application/pdf', 'image/jpeg', 'image/png', 'image/webp', 'image/gif')
    resp = FileResponse(f.open('rb'), content_type=ctype if inline else 'application/octet-stream')
    ascii_ten = (ten_goc or 'tep').encode('ascii', 'ignore').decode() or 'tep'
    ascii_ten = ''.join(c if c.isalnum() or c in '._-' else '_' for c in ascii_ten)
    resp['Content-Disposition'] = (f'{"inline" if inline else "attachment"}; filename="{ascii_ten}"; '
                                   f"filename*=UTF-8''{quote(ten_goc or 'tep')}")
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['X-Ten-Tep'] = quote(ten_goc or 'tep')
    return resp


class DanhMucViewSet(viewsets.ModelViewSet):
    queryset = DanhMuc.objects.all()
    serializer_class = DanhMucSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        slug = self.request.query_params.get('slug')
        if slug:
            qs = qs.filter(slug=slug)
        active = self.request.query_params.get('is_active')
        if active is not None:
            qs = qs.filter(is_active=(active.lower() == 'true'))
        for co in ('show_on_homepage', 'show_on_navbar'):
            v = self.request.query_params.get(co)
            if v is not None:
                qs = qs.filter(**{co: v.lower() in ('true', '1')})
        return qs


def loc_cong_khai_bai(qs):
    return qs.filter(is_published=True, ngay_dang__lte=timezone.now())


class BaiVietViewSet(viewsets.ModelViewSet):
    queryset = BaiViet.objects.select_related('category').prefetch_related('tep_dinh_kem')
    serializer_class = BaiVietSerializer
    pagination_class = PhanTrangTuyChon

    SAP_XEP = {
        'moi_nhat': ['-noi_bat', '-ngay_dang', '-id'], 'moi_nhat_thuan': ['-ngay_dang', '-id'],
        'cu_nhat': ['ngay_dang', 'id'], 'xem_nhieu': ['-luot_xem', '-ngay_dang'],
        'chia_se_nhieu': ['-luot_chia_se', '-ngay_dang'], 'cap_nhat': ['-updated_at'], 'tieu_de': ['tieu_de'],
        'thu_tu': ['thu_tu', '-ngay_dang'],
    }

    def get_serializer_class(self):
        if self.action == 'list' and self.request.query_params.get('gon') in ('1', 'true'):
            return BaiVietGonSerializer
        return BaiVietSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if not _xem_ban_nhap(self.request):
            qs = loc_cong_khai_bai(qs)
        else:
            tt = p.get('trang_thai')
            now = timezone.now()
            if tt == 'NHAP':
                qs = qs.filter(is_published=False)
            elif tt == 'HEN_GIO':
                qs = qs.filter(is_published=True, ngay_dang__gt=now)
            elif tt == 'DA_DANG':
                qs = qs.filter(is_published=True, ngay_dang__lte=now)
        if p.get('slug'):
            qs = qs.filter(slug=p['slug'])
        if p.get('category'):
            qs = qs.filter(category_id=p['category']) if p['category'] != '0' else qs.filter(category__isnull=True)
        if p.get('category__slug'):
            qs = qs.filter(category__slug=p['category__slug'])
        if p.get('nguoi_dang'):
            qs = qs.filter(nguoi_dang=p['nguoi_dang'])
        if p.get('noi_bat') in ('1', 'true'):
            qs = qs.filter(noi_bat=True)
        if p.get('exclude'):
            qs = qs.exclude(pk__in=[x for x in p['exclude'].split(',') if x.isdigit()])
        q = (p.get('search') or p.get('q') or '').strip()
        if q:
            for tu in bo_dau(q).split()[:8]:
                qs = qs.filter(chuoi_tim_kiem__contains=tu)
        if self.action == 'list':
            qs = qs.annotate(so_tep=Count('tep_dinh_kem', distinct=True))
        qs = qs.order_by(*self.SAP_XEP.get(p.get('ordering') or 'moi_nhat', self.SAP_XEP['moi_nhat']))
        return qs

    def list(self, request, *args, **kwargs):
        n = _gioi_han(request)
        if n and 'page' not in request.query_params:
            qs = self.filter_queryset(self.get_queryset())[:n]
            return Response(self.get_serializer(qs, many=True).data)
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        tk = _ten_tai_khoan(self.request)
        ten = (self.request.data.get('ten_nguoi_dang') or '').strip() or tk
        serializer.save(nguoi_dang=tk, ten_nguoi_dang=ten, nguoi_sua=tk,
                        ten_nguoi_sua=(self.request.data.get('ten_nguoi_sua') or ten))

    def perform_update(self, serializer):
        tk = _ten_tai_khoan(self.request)
        serializer.save(nguoi_sua=tk, ten_nguoi_sua=(self.request.data.get('ten_nguoi_sua') or tk))

    @action(detail=True, methods=['post'])
    def xem(self, request, pk=None):
        """Gateway gọi khi có người mở bài (đã lọc trùng theo phiên, bỏ qua bot)."""
        bai = self.get_object()
        BaiViet.objects.filter(pk=bai.pk).update(luot_xem=F('luot_xem') + 1)
        _cong_thong_ke(bai.pk, luot_xem=1)
        return Response({'luot_xem': bai.luot_xem + 1})

    @action(detail=True, methods=['post'], url_path='chia-se')
    def chia_se(self, request, pk=None):
        bai = self.get_object()
        kenh = request.data.get('kenh') or 'khac'
        if kenh not in dict(LuotChiaSe.KENH):
            kenh = 'khac'
        LuotChiaSe.objects.create(bai_viet=bai, kenh=kenh)
        BaiViet.objects.filter(pk=bai.pk).update(luot_chia_se=F('luot_chia_se') + 1)
        _cong_thong_ke(bai.pk, luot_chia_se=1)
        return Response({'luot_chia_se': bai.luot_chia_se + 1})

    @action(detail=True, methods=['post'], url_path='nhan-ban')
    def nhan_ban(self, request, pk=None):
        """Tạo bản sao (bản nháp) để soạn bài tương tự."""
        goc = self.get_object()
        tk = _ten_tai_khoan(request)
        ban = BaiViet.objects.create(
            tieu_de=f'{goc.tieu_de} (bản sao)'[:200], noi_dung=goc.noi_dung, hinh_anh=goc.hinh_anh,
            category=goc.category, summary=goc.summary, is_published=False, thu_tu=goc.thu_tu,
            nguoi_dang=tk, ten_nguoi_dang=request.data.get('ten_nguoi_dang') or tk, nguoi_sua=tk,
            ten_nguoi_sua=request.data.get('ten_nguoi_dang') or tk)
        return Response(BaiVietSerializer(ban, context={'request': request}).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'], url_path='nguoi-dang')
    def nguoi_dang(self, request):
        """Danh sách người đã đăng bài (lọc trên trang quản trị) – chỉ cán bộ."""
        if not _xem_ban_nhap(request):
            return Response({'detail': 'Không có quyền.'}, status=403)
        rows = (BaiViet.objects.exclude(nguoi_dang='').values('nguoi_dang')
                .annotate(so_bai=Count('id')).order_by('nguoi_dang'))
        ten = dict(BaiViet.objects.exclude(nguoi_dang='').values_list('nguoi_dang', 'ten_nguoi_dang'))
        return Response([{'nguoi_dang': r['nguoi_dang'], 'ten': ten.get(r['nguoi_dang']) or r['nguoi_dang'],
                          'so_bai': r['so_bai']} for r in rows])


class TepDinhKemViewSet(viewsets.ModelViewSet):
    """Tệp đính kèm của bài viết / văn bản. Tải lên nhiều tệp một lần (trường 'file' lặp lại)."""
    queryset = TepDinhKem.objects.select_related('bai_viet', 'van_ban')
    serializer_class = TepDinhKemSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if not _xem_ban_nhap(self.request):
            now = timezone.now()
            qs = qs.filter(Q(bai_viet__is_published=True, bai_viet__ngay_dang__lte=now)
                           | Q(van_ban__is_active=True))
        p = self.request.query_params
        if p.get('bai_viet'):
            qs = qs.filter(bai_viet_id=p['bai_viet'])
        if p.get('van_ban'):
            qs = qs.filter(van_ban_id=p['van_ban'])
        return qs

    def create(self, request, *args, **kwargs):
        files = request.FILES.getlist('file') or request.FILES.getlist('files')
        if not files:
            raise ValidationError({'file': 'Chưa chọn tệp.'})
        toi_da = 20
        if len(files) > toi_da:
            raise ValidationError({'file': f'Tối đa {toi_da} tệp mỗi lần tải lên.'})
        bai_id, vb_id = request.data.get('bai_viet'), request.data.get('van_ban')
        if bool(bai_id) == bool(vb_id):
            raise ValidationError({'detail': 'Cần chỉ định đúng một trong bai_viet hoặc van_ban.'})
        if bai_id and not BaiViet.objects.filter(pk=bai_id).exists():
            raise ValidationError({'bai_viet': 'Không tìm thấy bài viết.'})
        if vb_id and not VanBanQuyChe.objects.filter(pk=vb_id).exists():
            raise ValidationError({'van_ban': 'Không tìm thấy văn bản.'})
        loi, hop_le = [], []
        for f in files:
            try:
                _duoi, mime = kiem_tra_tep(f)
                hop_le.append((f, mime))
            except ValidationError as e:
                loi.append(e.detail[0] if isinstance(e.detail, list) else str(e.detail))
        if loi:
            raise ValidationError({'file': loi})
        loc = {'bai_viet_id': bai_id} if bai_id else {'van_ban_id': vb_id}
        thu_tu = (TepDinhKem.objects.filter(**loc).order_by('-thu_tu').values_list('thu_tu', flat=True).first() or 0)
        tk = _ten_tai_khoan(request)
        tao = []
        for i, (f, mime) in enumerate(hop_le, 1):
            tao.append(TepDinhKem.objects.create(file=f, ten_goc=f.name[:255], kich_thuoc=f.size, loai=mime,
                                                 thu_tu=thu_tu + i, nguoi_tai_len=tk, **loc))
        return Response(TepDinhKemSerializer(tao, many=True, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def tai(self, request, pk=None):
        """?dem=1: cộng lượt tải (Gateway gọi khi người xem bấm tải). ?inline=1: hiển thị PDF / ảnh."""
        tep = self.get_object()
        if request.query_params.get('dem') == '1':
            TepDinhKem.objects.filter(pk=tep.pk).update(luot_tai=F('luot_tai') + 1)
            if tep.bai_viet_id:
                _cong_thong_ke(tep.bai_viet_id, luot_tai=1)
        return _tra_tep(tep.file, tep.ten_goc, inline=request.query_params.get('inline') == '1')


class AnhTaiLenViewSet(viewsets.ModelViewSet):
    """Ảnh chèn vào nội dung từ trình soạn thảo."""
    queryset = AnhTaiLen.objects.all()
    serializer_class = AnhTaiLenSerializer
    http_method_names = ['get', 'post', 'delete', 'head', 'options']
    pagination_class = PhanTrangTuyChon

    def create(self, request, *args, **kwargs):
        f = request.FILES.get('upload') or request.FILES.get('file')
        if not f:
            raise ValidationError({'file': 'Chưa chọn ảnh.'})
        kiem_tra_anh(f)
        anh = AnhTaiLen.objects.create(file=f, ten_goc=f.name[:255], kich_thuoc=f.size,
                                       nguoi_tai_len=_ten_tai_khoan(request))
        return Response(AnhTaiLenSerializer(anh, context={'request': request}).data, status=status.HTTP_201_CREATED)


class SliderViewSet(viewsets.ModelViewSet):
    queryset = Slider.objects.all()
    serializer_class = SliderSerializer


class QuickLinkViewSet(viewsets.ModelViewSet):
    queryset = QuickLink.objects.all()
    serializer_class = QuickLinkSerializer


class VanBanQuyCheViewSet(viewsets.ModelViewSet):
    queryset = VanBanQuyChe.objects.prefetch_related('tep_dinh_kem')
    serializer_class = VanBanQuyCheSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if not _xem_ban_nhap(self.request):
            qs = qs.filter(is_active=True)
        if p.get('slug'):
            qs = qs.filter(slug=p['slug'])
        if p.get('loai'):
            qs = qs.filter(loai=p['loai'])
        q = (p.get('search') or p.get('q') or '').strip()
        if q:
            for tu in bo_dau(q).split()[:8]:
                qs = qs.filter(chuoi_tim_kiem__contains=tu)
        return qs

    def perform_create(self, serializer):
        tk = _ten_tai_khoan(self.request)
        serializer.save(nguoi_dang=tk, ten_nguoi_dang=(self.request.data.get('ten_nguoi_dang') or tk))

    @action(detail=True, methods=['post'])
    def xem(self, request, pk=None):
        vb = self.get_object()
        VanBanQuyChe.objects.filter(pk=vb.pk).update(luot_xem=F('luot_xem') + 1)
        return Response({'luot_xem': vb.luot_xem + 1})

    @action(detail=True, methods=['get'])
    def file(self, request, pk=None):
        """Tệp đính kèm kiểu cũ (một tệp / văn bản)."""
        import os
        vb = self.get_object()
        if not vb.file_dinh_kem:
            raise Http404
        return _tra_tep(vb.file_dinh_kem, os.path.basename(vb.file_dinh_kem.name),
                        inline=request.query_params.get('inline') == '1')


# ---------------------------------------------------------------- khoảng thời gian thống kê
KY_THONG_KE = {            # mã: (nhãn, số ngày | None, số tháng | None)
    '7n': ('7 ngày', 7, None), '14n': ('14 ngày', 14, None), '1t': ('1 tháng', None, 1),
    '1q': ('1 quý', None, 3), '6t': ('6 tháng', None, 6), '1nam': ('1 năm', None, 12),
}
KY_MAC_DINH = '1t'
TOI_DA_NGAY = 1100         # khoảng tùy chọn tối đa ~3 năm


def _cong_thang(d, so_thang):
    thang = d.month - 1 + so_thang
    nam, thang = d.year + thang // 12, thang % 12 + 1
    return date(nam, thang, min(d.day, calendar.monthrange(nam, thang)[1]))


def _doc_ngay(text):
    try:
        return date.fromisoformat((text or '').strip()[:10])
    except ValueError:
        return None


def khoang_thong_ke(params, hom_nay):
    """Trả (tu, den, ma_ky, ten_ky). ?ky=7n|14n|1t|1q|6t|1nam, hoặc ?tu_ngay=&den_ngay= (YYYY-MM-DD), hoặc ?ngay=N (cũ)."""
    if params.get('tu_ngay') or params.get('den_ngay'):
        tu, den = _doc_ngay(params.get('tu_ngay')), _doc_ngay(params.get('den_ngay')) or hom_nay
        if not tu:
            raise ValidationError({'tu_ngay': 'Chọn ngày bắt đầu (định dạng YYYY-MM-DD).'})
        den = min(den, hom_nay)
        if tu > den:
            raise ValidationError({'tu_ngay': 'Ngày bắt đầu phải trước ngày kết thúc (và không sau hôm nay).'})
        if (den - tu).days + 1 > TOI_DA_NGAY:
            raise ValidationError({'tu_ngay': 'Khoảng thời gian tối đa 3 năm.'})
        return tu, den, 'tuy_chon', f"{tu.strftime('%d/%m/%Y')} – {den.strftime('%d/%m/%Y')}"
    ma = params.get('ky')
    if ma not in KY_THONG_KE and params.get('ngay'):          # tương thích ?ngay=7|30|90|365
        try:
            so = max(1, min(int(params.get('ngay')), 366))
            return hom_nay - timedelta(days=so - 1), hom_nay, f'{so}n', f'{so} ngày'
        except ValueError:
            pass
    ma = ma if ma in KY_THONG_KE else KY_MAC_DINH
    ten, so_ngay, so_thang = KY_THONG_KE[ma]
    tu = hom_nay - timedelta(days=so_ngay - 1) if so_ngay else _cong_thang(hom_nay, -so_thang) + timedelta(days=1)
    return tu, hom_nay, ma, ten


def nhom_mac_dinh(so_ngay):
    return 'ngay' if so_ngay <= 92 else 'tuan' if so_ngay <= 200 else 'thang'


def gop_chuoi(theo_ngay, tu, den, nhom):
    """Gộp số liệu từng ngày thành chuỗi theo ngày / tuần (thứ 2 – CN) / tháng, cắt theo [tu, den]."""
    buckets = []
    d = tu
    while d <= den:
        if nhom == 'tuan':
            cuoi = min(d + timedelta(days=6 - d.weekday()), den)
            nhan = f"{d.strftime('%d/%m')}–{cuoi.strftime('%d/%m')}"
        elif nhom == 'thang':
            cuoi = min(date(d.year, d.month, calendar.monthrange(d.year, d.month)[1]), den)
            nhan = d.strftime('%m/%Y')
        else:
            cuoi, nhan = d, d.strftime('%d/%m')
        r = {'nhan': nhan, 'tu': d.isoformat(), 'den': cuoi.isoformat(), 'xem': 0, 'chia_se': 0, 'tai': 0}
        x = d
        while x <= cuoi:
            ngay = theo_ngay.get(x) or {}
            for k in ('xem', 'chia_se', 'tai'):
                r[k] += ngay.get(k) or 0
            x += timedelta(days=1)
        buckets.append(r)
        d = cuoi + timedelta(days=1)
    return buckets


class ThongKeView(APIView):
    """Số liệu cho dashboard CMS (chỉ cán bộ / Gateway).
    ?ky=7n|14n|1t|1q|6t|1nam hoặc ?tu_ngay=YYYY-MM-DD&den_ngay=YYYY-MM-DD; ?nhom=ngay|tuan|thang (mặc định tự chọn)."""

    def get(self, request):
        from .authentication import STAFF_ROLES
        if (getattr(request.user, 'role', '') or '') not in STAFF_ROLES | {'service'}:
            return Response({'detail': 'Không có quyền.'}, status=403)
        now = timezone.now()
        hom_nay = timezone.localdate()
        tu, den, ma_ky, ten_ky = khoang_thong_ke(request.query_params, hom_nay)
        so_ngay = (den - tu).days + 1
        tu_truoc, den_truoc = tu - timedelta(days=so_ngay), tu - timedelta(days=1)
        nhom = request.query_params.get('nhom')
        nhom = nhom if nhom in ('ngay', 'tuan', 'thang') else nhom_mac_dinh(so_ngay)

        bai = BaiViet.objects.all()
        tong_bai = bai.aggregate(xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se'))
        tep = TepDinhKem.objects.aggregate(so=Count('id'), dung_luong=Sum('kich_thuoc'), tai=Sum('luot_tai'))
        anh = AnhTaiLen.objects.aggregate(so=Count('id'), dung_luong=Sum('kich_thuoc'))

        tk = ThongKeNgay.objects.filter(ngay__gte=tu, ngay__lte=den)
        ky = tk.aggregate(xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se'), tai=Sum('luot_tai'))
        ky_truoc = ThongKeNgay.objects.filter(ngay__gte=tu_truoc, ngay__lte=den_truoc).aggregate(
            xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se'), tai=Sum('luot_tai'))

        theo_ngay_map = {r['ngay']: r for r in tk.values('ngay').annotate(
            xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se'), tai=Sum('luot_tai'))}
        theo_ngay = gop_chuoi(theo_ngay_map, tu, den, 'ngay')
        chuoi = theo_ngay if nhom == 'ngay' else gop_chuoi(theo_ngay_map, tu, den, nhom)
        theo_ngay = [{'ngay': r['tu'], 'xem': r['xem'], 'chia_se': r['chia_se'], 'tai': r['tai']} for r in theo_ngay]

        top_ky = list(tk.values('bai_viet_id').annotate(xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se'))
                      .order_by('-xem')[:10])
        thong_tin = {b.id: b for b in BaiViet.objects.filter(pk__in=[r['bai_viet_id'] for r in top_ky])}
        top_ky = [{'id': r['bai_viet_id'], 'tieu_de': thong_tin[r['bai_viet_id']].tieu_de,
                   'slug': thong_tin[r['bai_viet_id']].slug,
                   'ten_nguoi_dang': thong_tin[r['bai_viet_id']].ten_nguoi_dang,
                   'xem': r['xem'] or 0, 'chia_se': r['chia_se'] or 0}
                  for r in top_ky if r['bai_viet_id'] in thong_tin and (r['xem'] or r['chia_se'])]

        def _gon(qs):
            return [{'id': b.id, 'tieu_de': b.tieu_de, 'slug': b.slug, 'ten_nguoi_dang': b.ten_nguoi_dang,
                     'luot_xem': b.luot_xem, 'luot_chia_se': b.luot_chia_se, 'trang_thai': b.trang_thai,
                     'ngay_dang': b.ngay_dang, 'category': b.category.name if b.category else ''} for b in qs]

        # Theo danh mục / người đăng: số bài + lượt trong kỳ (từ thống kê ngày) + tổng mọi thời điểm
        xem_dm = {r['bai_viet__category__name']: r for r in tk.values('bai_viet__category__name').annotate(
            xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se'))}
        xem_nd = {r['bai_viet__nguoi_dang']: r for r in tk.values('bai_viet__nguoi_dang').annotate(
            xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se'))}
        theo_danh_muc = list(bai.values('category__name').annotate(
            so_bai=Count('id'), xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se')))
        theo_nguoi_dang = list(bai.values('nguoi_dang', 'ten_nguoi_dang').annotate(
            so_bai=Count('id'), xem=Sum('luot_xem'), chia_se=Sum('luot_chia_se')))
        bai_ky = bai.filter(created_at__date__gte=tu, created_at__date__lte=den)
        so_bai_ky_dm = dict(bai_ky.values_list('category__name').annotate(n=Count('id')))
        so_bai_ky_nd = dict(bai_ky.values_list('nguoi_dang').annotate(n=Count('id')))
        kenh = dict(LuotChiaSe.KENH)
        theo_kenh = [{'kenh': kenh.get(r['kenh'], r['kenh']), 'so': r['so']} for r in
                     LuotChiaSe.objects.filter(created_at__date__gte=tu, created_at__date__lte=den).values('kenh')
                     .annotate(so=Count('id')).order_by('-so')]
        top_tep = list(TepDinhKem.objects.filter(luot_tai__gt=0).select_related('bai_viet', 'van_ban')
                       .order_by('-luot_tai')[:8])

        def _dm(r):
            ky_r = xem_dm.get(r['category__name']) or {}
            return {'ten': r['category__name'] or '(Chưa phân loại)', 'so_bai': r['so_bai'],
                    'bai_moi_ky': so_bai_ky_dm.get(r['category__name'], 0),
                    'xem': r['xem'] or 0, 'chia_se': r['chia_se'] or 0,
                    'xem_ky': ky_r.get('xem') or 0, 'chia_se_ky': ky_r.get('chia_se') or 0}

        def _nd(r):
            ky_r = xem_nd.get(r['nguoi_dang']) or {}
            return {'tai_khoan': r['nguoi_dang'], 'ten': r['ten_nguoi_dang'] or r['nguoi_dang'] or '(Không rõ)',
                    'so_bai': r['so_bai'], 'bai_moi_ky': so_bai_ky_nd.get(r['nguoi_dang'], 0),
                    'xem': r['xem'] or 0, 'chia_se': r['chia_se'] or 0,
                    'xem_ky': ky_r.get('xem') or 0, 'chia_se_ky': ky_r.get('chia_se') or 0}

        thu_tu = (lambda x: (-x['xem_ky'], -x['xem']))
        return Response({
            'so_ngay': so_ngay, 'tu_ngay': tu.isoformat(), 'den_ngay': den.isoformat(),
            'ky_ma': ma_ky, 'ten_ky': ten_ky, 'nhom': nhom,
            'ky_truoc_tu': tu_truoc.isoformat(), 'ky_truoc_den': den_truoc.isoformat(),
            'tong': {
                'so_bai': bai.count(),
                'da_dang': bai.filter(is_published=True, ngay_dang__lte=now).count(),
                'nhap': bai.filter(is_published=False).count(),
                'hen_gio': bai.filter(is_published=True, ngay_dang__gt=now).count(),
                'noi_bat': bai.filter(noi_bat=True).count(),
                'bai_moi_trong_ky': bai_ky.count(),
                'luot_xem': tong_bai['xem'] or 0, 'luot_chia_se': tong_bai['chia_se'] or 0,
                'luot_tai': tep['tai'] or 0,
                'so_tep': tep['so'] or 0, 'dung_luong_tep': tep['dung_luong'] or 0,
                'so_anh': anh['so'] or 0, 'dung_luong_anh': anh['dung_luong'] or 0,
                'so_van_ban': VanBanQuyChe.objects.count(), 'so_danh_muc': DanhMuc.objects.count(),
            },
            'ky': {k: ky[k] or 0 for k in ('xem', 'chia_se', 'tai')},
            'ky_truoc': {k: ky_truoc[k] or 0 for k in ('xem', 'chia_se', 'tai')},
            'theo_ngay': theo_ngay,
            'chuoi': chuoi,
            'top_trong_ky': top_ky,
            'top_xem': _gon(bai.select_related('category').order_by('-luot_xem')[:10]),
            'top_chia_se': _gon(bai.select_related('category').filter(luot_chia_se__gt=0)
                                .order_by('-luot_chia_se')[:10]),
            'bai_moi': _gon(bai.select_related('category').order_by('-created_at')[:8]),
            'theo_danh_muc': sorted((_dm(r) for r in theo_danh_muc), key=thu_tu),
            'theo_nguoi_dang': sorted((_nd(r) for r in theo_nguoi_dang), key=thu_tu),
            'theo_kenh_chia_se': theo_kenh,
            'top_tep': [{'id': t.id, 'ten': t.ten_goc, 'luot_tai': t.luot_tai, 'kich_thuoc': t.kich_thuoc,
                         'bai': t.bai_viet.tieu_de if t.bai_viet else (t.van_ban.tieu_de if t.van_ban else '')}
                        for t in top_tep],
        })
