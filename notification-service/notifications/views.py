from django.db.models import Count, Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

import mimetypes
import os

from django.http import FileResponse, Http404
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from .models import ThongBao, CanhBao, YeuCauHoTro, PhanHoiYeuCau
from .serializers import ThongBaoSerializer, CanhBaoSerializer, YeuCauHoTroSerializer, PhanHoiYeuCauSerializer
from .warning_utils import create_warnings
from .authentication import loc_theo_pham_vi


class ThongBaoViewSet(viewsets.ModelViewSet):
    queryset = ThongBao.objects.all().order_by('-created_at')
    serializer_class = ThongBaoSerializer


class CanhBaoViewSet(viewsets.ModelViewSet):
    """Cảnh báo CĐR. Lọc: ?sinh_vien_id=, ?dot_gui=, ?muc_do=, ?da_gui="""
    queryset = CanhBao.objects.all()
    serializer_class = CanhBaoSerializer

    def get_queryset(self):
        qs = loc_theo_pham_vi(CanhBao.objects.all(), self.request)
        p = self.request.query_params
        if p.get('sinh_vien_id'):
            qs = qs.filter(sinh_vien_id=p['sinh_vien_id'])
        if p.get('dot_gui'):
            qs = qs.filter(dot_gui=p['dot_gui'])
        if p.get('muc_do'):
            qs = qs.filter(muc_do=p['muc_do'])
        if p.get('da_gui') in ('true', 'false'):
            qs = qs.filter(da_gui=p['da_gui'] == 'true')
        if p.get('limit', '').isdigit():
            qs = qs[:int(p['limit'])]
        return qs

    @action(detail=False, methods=['post'], url_path='gui-hang-loat')
    def gui_hang_loat(self, request):
        """
        Body: {students: [...bản ghi bulk-cdr-status...], tieu_de, noi_dung, gui_email, dedupe_days, nguoi_gui}
        Nội dung hỗ trợ biến {ho_ten} {ma_sv} {lop} {khoa_hoc} {khoa} {ly_do} {ngoai_ngu} {cntt}.
        """
        d = request.data
        students = d.get('students') or []
        if not isinstance(students, list) or not d.get('noi_dung'):
            return Response({'error': 'Thiếu danh sách sinh viên hoặc nội dung'}, status=400)
        result = create_warnings(
            students, d.get('tieu_de') or 'Cảnh báo chuẩn đầu ra', d['noi_dung'],
            gui_email=bool(d.get('gui_email', True)), dedupe_days=int(d.get('dedupe_days') or 0),
            nguoi_gui=d.get('nguoi_gui') or getattr(request.user, 'username', ''),
        )
        return Response(result, status=201)

    @action(detail=False, methods=['get'], url_path='lich-su')
    def lich_su(self, request):
        """Tổng hợp theo lượt gửi."""
        rows = (loc_theo_pham_vi(CanhBao.objects.all(), request).exclude(dot_gui='').values('dot_gui', 'nguoi_gui', 'tu_dong')
                .annotate(tong=Count('id'), da_gui_email=Count('id', filter=Q(da_gui=True)),
                          loi=Count('id', filter=~Q(loi_gui='')))
                .order_by('-dot_gui'))
        out = []
        for r in rows[:100]:
            first = CanhBao.objects.filter(dot_gui=r['dot_gui']).order_by('id').first()
            r['tieu_de'] = first.tieu_de if first else ''
            r['created_at'] = first.created_at if first else None
            out.append(r)
        out.sort(key=lambda r: str(r['created_at'] or ''), reverse=True)
        return Response(out)

    @action(detail=True, methods=['post'], url_path='da-xem')
    def da_xem(self, request, pk=None):
        cb = self.get_object()
        cb.da_xem = True
        cb.save(update_fields=['da_xem'])
        return Response({'ok': True})


MAX_TEP = 10 * 1024 * 1024
DUOI_TEP = ('.pdf', '.jpg', '.jpeg', '.png', '.doc', '.docx', '.xls', '.xlsx', '.zip')


def _kiem_tra_tep(f):
    if not f:
        return None
    if f.size > MAX_TEP:
        return 'Tệp đính kèm tối đa 10 MB'
    if os.path.splitext(f.name)[1].lower() not in DUOI_TEP:
        return 'Chỉ nhận PDF, ảnh, Word, Excel, ZIP'
    return None


def _file_response(field):
    if not field:
        raise Http404
    try:
        fh = field.open('rb')
    except (FileNotFoundError, ValueError):
        raise Http404
    name = os.path.basename(field.name)
    return FileResponse(fh, as_attachment=True, filename=name,
                        content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream')


class YeuCauHoTroViewSet(viewsets.ModelViewSet):
    """Yêu cầu hỗ trợ. Lọc: ?sinh_vien_id=, ?trang_thai=, ?loai=, ?q="""
    serializer_class = YeuCauHoTroSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        qs = YeuCauHoTro.objects.prefetch_related('phan_hoi')
        p = self.request.query_params
        if p.get('sinh_vien_id'):
            qs = qs.filter(sinh_vien_id=p['sinh_vien_id'])
        if p.get('trang_thai'):
            qs = qs.filter(trang_thai=p['trang_thai'])
        if p.get('loai'):
            qs = qs.filter(loai=p['loai'])
        if p.get('q'):
            q = p['q']
            qs = qs.filter(Q(tieu_de__icontains=q) | Q(ma_sv__icontains=q) | Q(ho_ten__icontains=q))
        return qs

    def create(self, request, *args, **kwargs):
        err = _kiem_tra_tep(request.FILES.get('tep_dinh_kem'))
        if err:
            return Response({'error': err}, status=400)
        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='phan-hoi')
    def phan_hoi(self, request, pk=None):
        yc = self.get_object()
        err = _kiem_tra_tep(request.FILES.get('tep_dinh_kem'))
        if err:
            return Response({'error': err}, status=400)
        if not (request.data.get('noi_dung') or '').strip():
            return Response({'error': 'Nội dung trống'}, status=400)
        la_sv = str(request.data.get('la_sinh_vien', '')).lower() in ('1', 'true', 'on')
        ph = PhanHoiYeuCau.objects.create(
            yeu_cau=yc, noi_dung=request.data['noi_dung'].strip(), nguoi_gui=request.data.get('nguoi_gui', ''),
            la_sinh_vien=la_sv, tep_dinh_kem=request.FILES.get('tep_dinh_kem'))
        trang_thai = request.data.get('trang_thai')
        if trang_thai in dict(YeuCauHoTro.TRANG_THAI):
            yc.trang_thai = trang_thai
        elif la_sv and yc.trang_thai in ('DA_TRA_LOI', 'DONG'):
            yc.trang_thai = 'MOI'
        elif not la_sv:
            yc.trang_thai = 'DA_TRA_LOI'
        if not la_sv:
            yc.nguoi_xu_ly = request.data.get('nguoi_gui', '') or yc.nguoi_xu_ly
            if yc.email and str(request.data.get('gui_email', '')).lower() in ('1', 'true', 'on'):
                try:
                    from django.core.mail import send_mail
                    from django.conf import settings
                    send_mail(f'[CFI HUMG] Trả lời yêu cầu #{yc.pk}: {yc.tieu_de}', ph.noi_dung,
                              getattr(settings, 'DEFAULT_FROM_EMAIL', None) or 'no-reply@humg.edu.vn', [yc.email],
                              fail_silently=True)
                except Exception:  # noqa: BLE001
                    pass
        yc.save()
        return Response(PhanHoiYeuCauSerializer(ph).data, status=201)

    @action(detail=True, methods=['get'], url_path='tep')
    def tep(self, request, pk=None):
        return _file_response(self.get_object().tep_dinh_kem)

    @action(detail=False, methods=['get'], url_path=r'phan-hoi-tep/(?P<ph_id>\d+)')
    def phan_hoi_tep(self, request, ph_id=None):
        ph = PhanHoiYeuCau.objects.filter(pk=ph_id).first()
        if not ph:
            raise Http404
        return _file_response(ph.tep_dinh_kem)

    @action(detail=False, methods=['get'], url_path='thong-ke')
    def thong_ke(self, request):
        rows = YeuCauHoTro.objects.values('trang_thai').annotate(n=Count('id'))
        return Response({r['trang_thai']: r['n'] for r in rows})
