"""
URL configuration for student_service project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from students.views import (
    KhoaViewSet, 
    NganhDaoTaoViewSet, 
    SinhVienViewSet,
    import_students,
    student_cdr_status   # <-- THÊM DÒNG NÀY
)  # thêm dòng này


from students.tep_tham_chieu import tep_tham_chieu  # noqa: E402

urlpatterns = [
    path('api/he-thong/tep-tham-chieu/', tep_tham_chieu, name='tep_tham_chieu'),
    path('admin/', admin.site.urls),
    path('api/', include('students.urls')),
     path('api/import-students/', import_students, name='import_students'),
     # trong student_service/urls.py
    path('api/sinhvien/<int:student_id>/cdr-status/', student_cdr_status, name='student_cdr_status'),
]

# Không phục vụ /media/ ở service: thư mục dùng chung chứa cả minh chứng chứng chỉ, tệp yêu cầu hỗ trợ.
# Ảnh đại diện được Gateway phục vụ qua /media/avatars/... (bắt buộc đăng nhập) – xem gateway/cms_views.media_an_toan.
