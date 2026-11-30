import mimetypes
import os

from django.db.models import Q
from django.http import FileResponse, Http404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from .models import DanhMucChungChi, ChungChi
from .serializers import DanhMucChungChiSerializer, ChungChiSerializer
from .authentication import loc_theo_pham_vi


class DanhMucChungChiViewSet(viewsets.ModelViewSet):
    """Lọc: ?is_active=true, ?loai=NGOAI_NGU|TIN_HOC, ?khoa=66 (chỉ chứng chỉ áp dụng cho khóa)."""
    queryset = DanhMucChungChi.objects.all()
    serializer_class = DanhMucChungChiSerializer
    pagination_class = None

    def get_queryset(self):
        qs = DanhMucChungChi.objects.all()
        p = self.request.query_params
        if p.get('is_active') in ('true', '1'):
            qs = qs.filter(is_active=True)
        if p.get('loai'):
            qs = qs.filter(loai=p['loai'])
        if (p.get('khoa') or '').isdigit():
            k = int(p['khoa'])
            qs = qs.filter(Q(khoa_tu__isnull=True) | Q(khoa_tu__lte=k)).filter(Q(khoa_den__isnull=True) | Q(khoa_den__gte=k))
        return qs


class ChungChiViewSet(viewsets.ModelViewSet):
    # ✅ Cần queryset cho DRF router
    queryset = ChungChi.objects.select_related('danh_muc').all()
    serializer_class = ChungChiSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        """Filter theo query params: sinh_vien_id, trang_thai, danh_muc. Cán bộ khoa / CVHT chỉ thấy SV trong phạm vi."""
        qs = loc_theo_pham_vi(super().get_queryset(), self.request)

        sinh_vien_id = self.request.query_params.get('sinh_vien_id')
        if sinh_vien_id:
            qs = qs.filter(sinh_vien_id=sinh_vien_id)

        trang_thai = self.request.query_params.get('trang_thai')
        if trang_thai:
            qs = qs.filter(trang_thai=trang_thai)

        danh_muc_id = self.request.query_params.get('danh_muc')
        if danh_muc_id:
            qs = qs.filter(danh_muc_id=danh_muc_id)

        return qs

    @action(detail=True, methods=['get'], url_path='file')
    def file(self, request, pk=None):
        cc = self.get_object()
        if not cc.file_minh_chung:
            raise Http404
        try:
            fh = cc.file_minh_chung.open('rb')
        except (FileNotFoundError, ValueError):
            raise Http404
        name = os.path.basename(cc.file_minh_chung.name)
        ctype = mimetypes.guess_type(name)[0] or 'application/octet-stream'
        inline = ctype in ('image/jpeg', 'image/png', 'image/webp', 'application/pdf')
        resp = FileResponse(fh, filename=name, as_attachment=not inline,
                            content_type=ctype if inline else 'application/octet-stream')
        resp['X-Content-Type-Options'] = 'nosniff'
        return resp
