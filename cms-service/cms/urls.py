from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (AnhTaiLenViewSet, BaiVietViewSet, DanhMucViewSet, QuickLinkViewSet, SliderViewSet,
                    TepDinhKemViewSet, ThongKeView, VanBanQuyCheViewSet)

router = DefaultRouter()
router.register(r'danhmuc', DanhMucViewSet)
router.register(r'baiviet', BaiVietViewSet)
router.register(r'slider', SliderViewSet)
router.register(r'quicklink', QuickLinkViewSet)
router.register(r'van-ban', VanBanQuyCheViewSet)
router.register(r'tep', TepDinhKemViewSet)          # không công khai: chỉ cán bộ / Gateway (token dịch vụ)
router.register(r'anh-tai-len', AnhTaiLenViewSet)   # không công khai

urlpatterns = [
    path('thong-ke/', ThongKeView.as_view(), name='cms_thong_ke'),
    path('', include(router.urls)),
]
