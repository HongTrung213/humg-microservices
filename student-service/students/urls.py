from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import HocKyViewSet, KhoaHocViewSet, KhoaViewSet, NganhDaoTaoViewSet, SinhVienViewSet
from .views import (import_students, bulk_cdr_status, ensure_students, student_cdr_status, cdr_thong_ke,
                    cau_hinh_canh_bao, TieuChiCDRViewSet, GhiChuTuVanViewSet)
from .xet_cdr import cdr_lam_moi, dot_xet_list, dot_xet_detail, dot_xet_ket_qua, dot_xet_chot, dot_xet_mo_khoa

router = DefaultRouter()
router.register(r'khoa-hoc', KhoaHocViewSet)
router.register(r'hoc-ky', HocKyViewSet)
router.register(r'khoa', KhoaViewSet)
router.register(r'nganh', NganhDaoTaoViewSet)
router.register(r'sinhvien', SinhVienViewSet)
router.register(r'tieu-chi', TieuChiCDRViewSet)
router.register(r'ghi-chu-tu-van', GhiChuTuVanViewSet, basename='ghi-chu-tu-van')

urlpatterns = [
    # Route tĩnh PHẢI đặt TRƯỚC router
    path('sinhvien/bulk-cdr-status/', bulk_cdr_status, name='bulk_cdr_status'),
    path('sinhvien/<int:student_id>/cdr-status/', student_cdr_status, name='student_cdr_status'),
    path('cdr/thong-ke/', cdr_thong_ke, name='cdr_thong_ke'),
    path('cdr/canh-bao/cau-hinh/', cau_hinh_canh_bao, name='cau_hinh_canh_bao'),
    path('cdr/lam-moi/', cdr_lam_moi, name='cdr_lam_moi'),
    path('cdr/dot-xet/', dot_xet_list, name='dot_xet_list'),
    path('cdr/dot-xet/<int:pk>/', dot_xet_detail, name='dot_xet_detail'),
    path('cdr/dot-xet/<int:pk>/ket-qua/', dot_xet_ket_qua, name='dot_xet_ket_qua'),
    path('cdr/dot-xet/<int:pk>/chot/', dot_xet_chot, name='dot_xet_chot'),
    path('cdr/dot-xet/<int:pk>/mo-khoa/', dot_xet_mo_khoa, name='dot_xet_mo_khoa'),
    path('import-students/', import_students, name='import_students'),
    path('ensure-students/', ensure_students, name='ensure_students'),
    path('', include(router.urls)),
]