from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ThongBaoViewSet, CanhBaoViewSet, YeuCauHoTroViewSet

router = DefaultRouter()
router.register(r'thongbao', ThongBaoViewSet)
router.register(r'canhbao', CanhBaoViewSet)
router.register(r'yeucau', YeuCauHoTroViewSet, basename='yeucau')

urlpatterns = [
    path('', include(router.urls)),
]
