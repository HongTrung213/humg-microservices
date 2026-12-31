"""Danh sách tệp mà CSDL của service này đang tham chiếu (FileField / ImageField).

Gateway gộp danh sách từ mọi service để biết tệp nào trong thư mục _media là "mồ côi" (không còn bản ghi
nào trỏ tới) trên trang Quản trị tệp. Chỉ quản trị viên hoặc token dịch vụ được gọi.
(Bản sao giống nhau ở mỗi service có lưu tệp.)
"""
from django.apps import apps
from django.conf import settings
from django.db import models
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

BO_QUA_APP = {'admin', 'auth', 'contenttypes', 'sessions', 'messages', 'staticfiles'}


class ChiQuanTriHoacDichVu(BasePermission):
    message = 'Chỉ quản trị viên hệ thống.'

    def has_permission(self, request, view):
        return (getattr(getattr(request, 'user', None), 'role', '') or '') in ('admin', 'service')


def danh_sach_tham_chieu():
    out = []
    for model in apps.get_models():
        if model._meta.app_label in BO_QUA_APP or model._meta.proxy:
            continue
        for f in model._meta.get_fields():
            if not isinstance(f, models.FileField):
                continue
            nguon = f'{model._meta.app_label}.{model.__name__}.{f.name}'
            qs = model._default_manager.exclude(**{f.name: ''}).exclude(**{f'{f.name}__isnull': True})
            for pk, path in qs.values_list('pk', f.name).iterator():
                out.append({'path': path, 'nguon': nguon, 'id': pk})
    return out


@api_view(['GET'])
@permission_classes([ChiQuanTriHoacDichVu])
def tep_tham_chieu(request):
    return Response({'service': getattr(settings, 'ROOT_URLCONF', '').split('.')[0], 'tep': danh_sach_tham_chieu()})
