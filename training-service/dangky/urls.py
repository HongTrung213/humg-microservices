from django.urls import path

from . import api, boiduong_api as bd

urlpatterns = [
    # Cán bộ Trung tâm
    path('dot/', api.dot_list, name='dk_dot_list'),
    path('dot/<int:campaign_id>/', api.dot_detail, name='dk_dot_detail'),
    path('dot/<int:campaign_id>/import-sinh-vien/', api.import_sinh_vien, name='dk_import_sv'),
    path('dot/<int:campaign_id>/import-tkb/', api.import_tkb, name='dk_import_tkb'),
    path('dot/<int:campaign_id>/mo-dong/', api.mo_dong, name='dk_mo_dong'),
    path('dot/<int:campaign_id>/si-so/', api.si_so, name='dk_si_so'),
    path('dot/<int:campaign_id>/xuat/', api.xuat_dot, name='dk_xuat_dot'),
    path('dot/<int:campaign_id>/sinh-vien/', api.them_sinh_vien, name='dk_them_sinh_vien'),
    path('dot/<int:campaign_id>/sinh-vien/<int:student_id>/', api.sinh_vien_detail, name='dk_sinh_vien'),
    path('dot/<int:campaign_id>/sinh-vien/<int:student_id>/doi-nhom/', api.doi_nhom, name='dk_doi_nhom'),
    path('dot/<int:campaign_id>/sinh-vien/<int:student_id>/go-nhom/', api.go_nhom, name='dk_go_nhom'),
    path('dot/<int:campaign_id>/nhom-moi/', api.nhom_editor, name='dk_nhom_moi'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/editor/', api.nhom_editor, name='dk_nhom_editor'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/', api.nhom_detail, name='dk_nhom'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/xuat/', api.xuat_nhom, name='dk_xuat_nhom'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/lich/', api.lich_them, name='dk_lich_them'),
    path('dot/<int:campaign_id>/nhom/<int:group_id>/lich/<int:schedule_id>/', api.lich_detail, name='dk_lich'),
    path('dot/<int:campaign_id>/ket-thuc-phan-lop/', bd.ket_thuc_phan_lop, name='dk_ket_thuc_phan_lop'),
    path('dot/<int:campaign_id>/de-xuat/', api.de_xuat_list, name='dk_de_xuat_list'),
    path('dot/<int:campaign_id>/de-xuat/<int:request_id>/', api.de_xuat_decide, name='dk_de_xuat_decide'),
    path('ngay-nghi/', api.ngay_nghi_list, name='dk_ngay_nghi_list'),
    path('ngay-nghi/<int:holiday_id>/', api.ngay_nghi_detail, name='dk_ngay_nghi'),
    # Lớp bồi dưỡng chuẩn đầu ra – cán bộ
    path('bd/cau-hinh/', bd.cau_hinh_list, name='bd_cau_hinh_list'),
    path('bd/cau-hinh/<str:loai>/', bd.cau_hinh_detail, name='bd_cau_hinh'),
    path('bd/canh-bao/', bd.canh_bao, name='bd_canh_bao'),
    path('bd/dang-ky/', bd.dang_ky_list, name='bd_dang_ky'),
    path('bd/dang-ky/them/', bd.them_dang_ky, name='bd_them'),
    path('bd/dang-ky/<int:dk_id>/', bd.xoa_dang_ky, name='bd_xoa'),
    path('bd/dang-ky/xuat/', bd.xuat_cho_xep, name='bd_xuat'),
    path('bd/dang-ky/doi-soat/xem-truoc/', bd.doi_soat_xem_truoc, name='bd_doi_soat_xem_truoc'),
    path('bd/dang-ky/trang-thai/', bd.doi_trang_thai, name='bd_trang_thai'),
    path('bd/tai-khoan/', bd.tai_khoan, name='bd_tai_khoan'),
    path('bd/sao-ke/xem-truoc/', bd.sao_ke_xem_truoc, name='bd_sao_ke_xem_truoc'),
    path('bd/sao-ke/xac-nhan/', bd.sao_ke_xac_nhan, name='bd_sao_ke_xac_nhan'),
    path('bd/phan-lop/', bd.tao_dot_phan_lop, name='bd_phan_lop'),
    # Lớp bồi dưỡng chuẩn đầu ra – sinh viên (qua Gateway)
    path('bd/sv/<str:ma_sv>/', bd.sv_tong_quan, name='bd_sv'),
    path('bd/sv/<str:ma_sv>/dang-ky/', bd.sv_dang_ky, name='bd_sv_dang_ky'),
    path('bd/sv/<str:ma_sv>/huy/<int:dk_id>/', bd.sv_huy, name='bd_sv_huy'),
    # Sinh viên – Gateway gọi thay mặt sinh viên đã đăng nhập
    path('sv/<str:ma_sv>/dot/', api.sv_dot_list, name='dk_sv_dot_list'),
    path('sv/<str:ma_sv>/dot/<int:campaign_id>/', api.sv_dot_detail, name='dk_sv_dot'),
    path('sv/<str:ma_sv>/dot/<int:campaign_id>/chon-nhom/', api.sv_chon_nhom, name='dk_sv_chon_nhom'),
    path('sv/<str:ma_sv>/dot/<int:campaign_id>/de-xuat/', api.sv_de_xuat, name='dk_sv_de_xuat'),
    path('sv/<str:ma_sv>/lop-dang-mo/', api.sv_lop_dang_mo, name='dk_sv_lop_dang_mo'),
]
