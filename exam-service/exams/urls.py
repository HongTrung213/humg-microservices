from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import dangkythi_api as dkt
from .views import DotThiViewSet, LichSuThiViewSet, BaoLuuDiemViewSet

router = DefaultRouter()
router.register(r'dotthi', DotThiViewSet)
router.register(r'lichsuthi', LichSuThiViewSet)
router.register(r'baoluudiem', BaoLuuDiemViewSet)

urlpatterns = [
    # Đăng ký dự thi CĐR
    path('dangkythi/dot/', dkt.cac_dot, name='dkt_cac_dot'),
    path('dangkythi/dot/<int:dot_id>/', dkt.danh_sach, name='dkt_danh_sach'),
    path('dangkythi/dot/<int:dot_id>/cau-hinh/', dkt.cau_hinh, name='dkt_cau_hinh'),
    path('dangkythi/dot/<int:dot_id>/them/', dkt.them, name='dkt_them'),
    path('dangkythi/dot/<int:dot_id>/xuat-doi-soat/', dkt.xuat_doi_soat, name='dkt_xuat_doi_soat'),
    path('dangkythi/dot/<int:dot_id>/xuat-du-thi/', dkt.xuat_du_thi, name='dkt_xuat_du_thi'),
    path('dangkythi/dot/<int:dot_id>/doi-soat/xem-truoc/', dkt.doi_soat_xem_truoc, name='dkt_doi_soat'),
    path('dangkythi/tai-khoan/', dkt.tai_khoan, name='dkt_tai_khoan'),
    path('dangkythi/trang-thai/', dkt.doi_trang_thai, name='dkt_trang_thai'),
    path('dangkythi/dang-ky/<int:dk_id>/hinh-thuc/', dkt.hinh_thuc, name='dkt_hinh_thuc'),
    path('dangkythi/hoan-tien/xuat/', dkt.xuat_hoan_tien, name='dkt_xuat_hoan'),
    path('dangkythi/sao-ke/xem-truoc/', dkt.sao_ke_xem_truoc, name='dkt_sao_ke'),
    path('dangkythi/sao-ke/xac-nhan/', dkt.sao_ke_xac_nhan, name='dkt_sao_ke_xac_nhan'),
    path('dangkythi/bao-co/', dkt.bao_co, name='dkt_bao_co'),
    path('dangkythi/sv/<str:ma_sv>/', dkt.sv_tong_quan, name='dkt_sv'),
    path('dangkythi/sv/<str:ma_sv>/dang-ky/<int:dot_id>/', dkt.sv_dang_ky, name='dkt_sv_dang_ky'),
    path('dangkythi/sv/<str:ma_sv>/huy/<int:dk_id>/', dkt.sv_huy, name='dkt_sv_huy'),
    path('', include(router.urls)),
]
