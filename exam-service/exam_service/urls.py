"""
URL configuration for exam_service project.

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
from exams.views import DotThiViewSet, LichSuThiViewSet, BaoLuuDiemViewSet
from exams.views import (
    DotThiViewSet,
    LichSuThiViewSet,
    BaoLuuDiemViewSet,
    import_exam_scores,import_exam_schedule
)

from exams.tep_tham_chieu import tep_tham_chieu  # noqa: E402

urlpatterns = [
    path('api/he-thong/tep-tham-chieu/', tep_tham_chieu, name='tep_tham_chieu'),
    path('admin/', admin.site.urls),
    path('api/', include('exams.urls')),
    path('api/import-exam-scores/', import_exam_scores, name='import_exam_scores'),
    path('api/import-exam-schedule/', import_exam_schedule, name='import_exam_schedule'),
]
