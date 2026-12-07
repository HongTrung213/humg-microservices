from django.urls import path

from . import api

urlpatterns = [
    # Cán bộ Trung tâm
    path('dot/', api.dot_list, name='dk_dot_list'),
    path('dot/<int:campaign_id>/', api.dot_detail, name='dk_dot_detail'),
    path('dot/<int:campaign_id>/import-sinh-vien/', api.import_sinh_vien, name='dk_import_sv'),
    path('dot/<int:campaign_id>/import-tkb/', api.import_tkb, name='dk_import_tkb'),
    path('dot/<int:campaign_id>/mo-dong/', api.mo_dong, name='dk_mo_dong'),
    path('dot/<int:campaign_id>/si-so/', api.si_so, name='dk_si_so'),
    path('dot/<int:campaign_id>/xuat/', api.xuat_dot, name='dk_xuat_dot'),
    path('dot/<int:campaign_id>/sinh-vien/<int:student_id>/', api.sinh_vien_detail, name='dk_sinh_vien'),
    path('dot/<int:campaign_id>/sinh-vien/<int:student_id>/doi-nhom/', api.doi_nhom, name='dk_doi_nhom'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/', api.nhom_detail, name='dk_nhom'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/xuat/', api.xuat_nhom, name='dk_xuat_nhom'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/lich/', api.lich_them, name='dk_lich_them'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/lich/<int:schedule_id>/', api.lich_detail, name='dk_lich'),
    # Sinh viên – Gateway gọi thay mặt sinh viên đã đăng nhập
    path('sv/<str:ma_sv>/dot/', api.sv_dot_list, name='dk_sv_dot_list'),
    path('sv/<str:ma_sv>/dot/<int:campaign_id>/', api.sv_dot_detail, name='dk_sv_dot'),
    path('sv/<str:ma_sv>/dot/<int:campaign_id>/chon-nhom/', api.sv_chon_nhom, name='dk_sv_chon_nhom'),
]
