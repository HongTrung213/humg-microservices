from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import chungnhan_api as cn
from .views import DanhMucChungChiViewSet, ChungChiViewSet

router = DefaultRouter()
router.register(r'danhmuc', DanhMucChungChiViewSet)
router.register(r'chungchi', ChungChiViewSet)

urlpatterns = [
    # Đăng ký nhận chứng nhận Tin học, Ngoại ngữ
    path('chungnhan/', cn.danh_sach, name='cn_danh_sach'),
    path('chungnhan/dem/', cn.dem, name='cn_dem'),
    path('chungnhan/cau-hinh/', cn.cau_hinh, name='cn_cau_hinh'),
    path('chungnhan/them/', cn.them, name='cn_them'),
    path('chungnhan/trang-thai/', cn.doi_trang_thai, name='cn_trang_thai'),
    path('chungnhan/xuat/', cn.xuat, name='cn_xuat'),
    path('chungnhan/sv/<str:ma_sv>/', cn.sv_tong_quan, name='cn_sv'),
    path('chungnhan/sv/<str:ma_sv>/dang-ky/', cn.sv_dang_ky, name='cn_sv_dang_ky'),
    path('chungnhan/sv/<str:ma_sv>/huy/<int:dk_id>/', cn.sv_huy, name='cn_sv_huy'),
    path('', include(router.urls)),
]
