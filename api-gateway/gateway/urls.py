from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from .token_api import HumgTokenRefreshView, HumgTokenView
from . import views as gateway_views
from . import cms_views
from . import file_admin_views
from . import dangky_views
from . import danh_muc_views
from . import boiduong_views
from . import chungnhan_views
from . import dangkythi_views
from . import cdr_views
from . import ta_chinh_khoa_views
from . import support_views
from . import cert_views
from . import account_views
from django.shortcuts import redirect

# app_name = 'manager'  # removed: root URLconf khong dung namespace
urlpatterns = [
    # JWT
    path('api/token/', HumgTokenView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', HumgTokenRefreshView.as_view(), name='token_refresh'),
    path('api/users/', include('users.urls')),
    path('api/', include('proxy.urls')),

    # Dashboard
    path('admin/dashboard/', gateway_views.admin_mofi_dashboard, name='admin_mofi_dashboard'),
    path('admin/dashboard/', gateway_views.admin_mofi_dashboard, name='admin_dashboard'),
    path('admin/report-dashboard/', gateway_views.report_dashboard, name='report_dashboard'),

    # Qu?n lý sinh viên
    path('admin/students/', gateway_views.student_list, name='student_list'),
    path('admin/students/add/', gateway_views.student_create, name='student_add'),
    path('admin/students/<int:student_id>/', gateway_views.student_detail, name='student_detail'),
    path('admin/students/<int:student_id>/delete/', gateway_views.student_delete, name='student_delete'),
    path('admin/students/<int:student_id>/edit/', gateway_views.student_edit, name='student_edit'),
    path('admin/students/import/', gateway_views.import_excel_student, name='import_excel_student'),
    path('admin/students/import/mau.xlsx', gateway_views.mau_import_sinh_vien, name='mau_import_sinh_vien'),

    # Qu?n lý khoa, ngành
    path('admin/khoa/', gateway_views.khoa_list, name='khoa_list'),
    path('admin/khoa/add/', gateway_views.khoa_create, name='khoa_add'),
    path('admin/khoa/<int:pk>/edit/', gateway_views.khoa_edit, name='khoa_edit'),
    path('admin/khoa/<int:pk>/delete/', gateway_views.khoa_delete, name='khoa_delete'),
    path('admin/khoa-hoc/', danh_muc_views.khoa_hoc_list, name='khoa_hoc_list'),
    path('admin/hoc-ky/', danh_muc_views.hoc_ky_list, name='hoc_ky_list'),
    path('admin/nganh/', gateway_views.nganh_list, name='nganh_list'),
    path('admin/nganh/add/', gateway_views.nganh_create, name='nganh_add'),
    path('admin/nganh/<int:pk>/edit/', gateway_views.nganh_edit, name='nganh_edit'),
    path('admin/nganh/<int:pk>/delete/', gateway_views.nganh_delete, name='nganh_delete'),

    # Qu?n lý danh m?c ch?ng ch?
    path('admin/chungchi/', gateway_views.chungchi_list, name='chungchi_list'),
    path('admin/chungchi/add/', gateway_views.chungchi_create, name='chungchi_add'),
    path('admin/chungchi/<int:pk>/edit/', gateway_views.chungchi_edit, name='chungchi_edit'),
    path('admin/chungchi/<int:pk>/delete/', gateway_views.chungchi_delete, name='chungchi_delete'),

    # Tiêu chí CÐR
    path('admin/tieu-chi/', cdr_views.tieu_chi_list, name='tieu_chi_list'),

    # Qu?n lý d?t thi
    path('admin/dot-thi/', gateway_views.dot_thi_list, name='dot_thi_list'),
    path('admin/dot-thi/create/', gateway_views.dot_thi_create, name='dot_thi_create'),
    path('admin/dot-thi/<int:pk>/', gateway_views.dot_thi_detail, name='dot_thi_detail'),
    path('admin/dot-thi/<int:pk>/tinh-lai/', gateway_views.dot_thi_tinh_lai, name='dot_thi_tinh_lai'),
    path('admin/dot-thi/<int:pk>/qd-cong-nhan/', gateway_views.dot_thi_qd_cong_nhan, name='dot_thi_qd_cong_nhan'),
    path('admin/dot-thi/<int:pk>/import/<str:kind>/', gateway_views.dot_thi_import, name='dot_thi_import'),

    # Import Excel
    path('admin/import/lich-thi-tdnn/', gateway_views.import_exam_data, {'loai': 'lich_thi_tdnn'}, name='import_lich_thi_tdnn'),
    path('admin/import/lich-thi-nn/', gateway_views.import_exam_data, {'loai': 'lich_thi_nn'}, name='import_lich_thi_nn'),
    path('admin/import/lich-thi-cntt/', gateway_views.import_exam_data, {'loai': 'lich_thi_cntt'}, name='import_lich_thi_cntt'),
    path('admin/import/diem-tdnn/', gateway_views.import_exam_data, {'loai': 'diem_tdnn'}, name='import_diem_tdnn'),
    path('admin/import/diem-cdr-nn/', gateway_views.import_exam_data, {'loai': 'diem_cdr_nn'}, name='import_diem_cdr_nn'),
    path('admin/import/diem-cntt/', gateway_views.import_exam_data, {'loai': 'diem_cntt'}, name='import_diem_cntt'),

    # Qu?n lý l?p b?i du?ng
    path('admin/classes/', gateway_views.class_list, name='class_list'),
    path('admin/classes/add/', gateway_views.class_create, name='class_add'),
    path('admin/classes/<int:pk>/edit/', gateway_views.class_edit, name='class_edit'),
    path('admin/classes/<int:pk>/delete/', gateway_views.class_delete, name='class_delete'),
    path('admin/classes/import/', gateway_views.import_class_list, name='import_class_list'),

    # CMS
    path('admin/cms/', cms_views.cms_dashboard, name='cms_dashboard'),
    path('admin/posts/', cms_views.post_list, name='post_list'),
    path('admin/posts/add/', cms_views.post_create, name='post_add'),
    path('admin/posts/<int:pk>/edit/', cms_views.post_edit, name='post_edit'),
    path('admin/posts/<int:pk>/delete/', cms_views.post_delete, name='post_delete'),
    path('admin/posts/<int:pk>/duplicate/', cms_views.post_duplicate, name='post_duplicate'),
    path('admin/posts/<int:pk>/quick/', cms_views.post_quick, name='post_quick'),
    path('admin/cms/tep/them/', cms_views.cms_tep_them, name='cms_tep_them'),
    path('admin/cms/tep/<int:tid>/', cms_views.cms_tep_xem, name='cms_tep_xem'),
    path('admin/cms/tep/<int:tid>/sua/', cms_views.cms_tep_sua, name='cms_tep_sua'),
    path('admin/cms/tep/<int:tid>/delete/', cms_views.cms_tep_xoa, name='cms_tep_xoa'),
    path('admin/cms/anh/', cms_views.cms_anh_list, name='cms_anh_list'),
    path('admin/cms/anh/tai-len/', cms_views.cms_anh_tai_len, name='cms_anh_tai_len'),
    path('admin/van-ban/', cms_views.van_ban_list, name='van_ban_list'),
    path('admin/van-ban/add/', cms_views.van_ban_create, name='van_ban_add'),
    path('admin/van-ban/<int:pk>/edit/', cms_views.van_ban_edit, name='van_ban_edit'),
    path('admin/van-ban/<int:pk>/delete/', cms_views.van_ban_delete, name='van_ban_delete'),
    path('admin/van-ban/<int:pk>/file/', cms_views.van_ban_file_admin, name='van_ban_file_admin'),
    path('admin/he-thong/tep/', file_admin_views.quan_tri_tep, name='quan_tri_tep'),
    path('admin/he-thong/tep/tai/', file_admin_views.quan_tri_tep_tai, name='quan_tri_tep_tai'),
    path('admin/he-thong/tep/don/', file_admin_views.quan_tri_tep_don, name='quan_tri_tep_don'),
    path('admin/he-thong/tep/thung-rac/', file_admin_views.quan_tri_thung_rac, name='quan_tri_thung_rac'),
    path('admin/categories/', gateway_views.category_list, name='category_list'),
    path('admin/categories/add/', gateway_views.category_create, name='category_add'),
    path('admin/categories/<int:pk>/edit/', gateway_views.category_edit, name='category_edit'),
    path('admin/categories/<int:pk>/delete/', gateway_views.category_delete, name='category_delete'),
    path('admin/sliders/', gateway_views.slider_list, name='slider_list'),
    path('admin/sliders/add/', gateway_views.slider_create, name='slider_add'),
    path('admin/sliders/<int:pk>/edit/', gateway_views.slider_edit, name='slider_edit'),
    path('admin/sliders/<int:pk>/delete/', gateway_views.slider_delete, name='slider_delete'),
    path('admin/quicklinks/', gateway_views.quicklink_list, name='quicklink_list'),
    path('admin/quicklinks/add/', gateway_views.quicklink_create, name='quicklink_add'),
    path('admin/quicklinks/<int:pk>/edit/', gateway_views.quicklink_edit, name='quicklink_edit'),
    path('admin/quicklinks/<int:pk>/delete/', gateway_views.quicklink_delete, name='quicklink_delete'),

    # Thông báo
    path('admin/thongbao/', gateway_views.thongbao_list, name='thongbao_list'),
    path('admin/thongbao/add/', gateway_views.thongbao_create, name='thongbao_add'),
    path('admin/thongbao/<int:pk>/edit/', gateway_views.thongbao_edit, name='thongbao_edit'),
    path('admin/thongbao/<int:pk>/delete/', gateway_views.thongbao_delete, name='thongbao_delete'),

    # Tài kho?n & nhóm quy?n
    path('admin/users/', gateway_views.user_list, name='user_list'),
    path('admin/users/add/', gateway_views.user_create, name='user_add'),
    path('admin/users/<int:pk>/edit/', gateway_views.user_edit, name='user_edit'),
    path('admin/users/<int:pk>/reset-password/', gateway_views.user_reset_password, name='user_reset_password'),
    path('admin/groups/', gateway_views.group_list, name='group_list'),
    path('admin/groups/add/', gateway_views.group_create, name='group_add'),
    path('admin/groups/<int:pk>/edit/', gateway_views.group_edit, name='group_edit'),

    # Các báo cáo & ch?c nang khác
    path('admin/phan-loai-sinh-vien/', cdr_views.phan_loai_sinh_vien, name='phan_loai_sinh_vien'),
    path('admin/danh-sach-canh-bao/', cdr_views.danh_sach_canh_bao, name='danh_sach_canh_bao'),
    path('admin/gui-canh-bao/', cdr_views.gui_canh_bao, name='gui_canh_bao'),
    path('admin/canh-bao/cau-hinh/', cdr_views.canh_bao_cau_hinh, name='canh_bao_cau_hinh'),
    path('admin/canh-bao/lich-su/', cdr_views.canh_bao_lich_su, name='canh_bao_lich_su'),
    path('admin/bao-cao-cdr/', cdr_views.bao_cao_cdr, name='bao_cao_cdr'),
    path('admin/xet-tot-nghiep/', cdr_views.xet_tot_nghiep, name='xet_tot_nghiep'),
    path('admin/ta-chinh-khoa/', ta_chinh_khoa_views.ta_chinh_khoa, name='ta_chinh_khoa'),
    path('admin/dot-xet-cdr/', cdr_views.dot_xet_list, name='dot_xet_list'),
    path('admin/dot-xet-cdr/<int:pk>/', cdr_views.dot_xet_detail, name='dot_xet_detail'),
    path('admin/dot-xet-cdr/<int:pk>/chot/', cdr_views.dot_xet_chot, name='dot_xet_chot'),
    path('admin/dot-xet-cdr/<int:pk>/mo-khoa/', cdr_views.dot_xet_mo_khoa, name='dot_xet_mo_khoa'),
    path('admin/dot-xet-cdr/<int:pk>/delete/', cdr_views.dot_xet_xoa, name='dot_xet_xoa'),
    path('admin/dot-xet-cdr/<int:pk>/export/', cdr_views.dot_xet_export, name='dot_xet_export'),
    path('admin/bao-cao/xuat/<str:loai>/', cdr_views.export_bao_cao, name='export_bao_cao'),
    path('admin/students/<int:student_id>/tu-van/', cdr_views.ghi_chu_tu_van, name='ghi_chu_tu_van'),
    path('admin/nhat-ky/', cdr_views.nhat_ky, name='nhat_ky'),
    path('admin/yeu-cau/', support_views.yeu_cau_list, name='yeu_cau_list'),
    path('admin/yeu-cau/<int:pk>/', support_views.yeu_cau_chi_tiet, name='yeu_cau_chi_tiet'),
    path('admin/yeu-cau/<int:pk>/tep/', support_views.yeu_cau_tep, name='yeu_cau_tep'),
    path('admin/yeu-cau/<int:pk>/tep/<int:ph_id>/', support_views.yeu_cau_tep, name='yeu_cau_tep_ph'),
    path('admin/bao-luu/', gateway_views.bao_luu_diem_list, name='bao_luu_diem_list'),
    path('admin/certificates/', cert_views.cert_list, name='cert_list'),
    path('admin/classes/registration/', gateway_views.registration_list, name='registration_list'),
    # Đăng ký lớp TĐNN theo đợt (dữ liệu ở training-service /api/dangky/)
    path('admin/dang-ky-lop/', dangky_views.dk_dot_list, name='dk_dot_list'),
    path('admin/dang-ky-lop/<int:did>/', dangky_views.dk_dot_detail, name='dk_dot_detail'),
    path('admin/dang-ky-lop/<int:did>/buoc-2/', dangky_views.dk_buoc_2, name='dk_buoc_2'),
    path('admin/dang-ky-lop/<int:did>/import-sinh-vien/', dangky_views.dk_import_sv, name='dk_import_sv'),
    path('admin/dang-ky-lop/<int:did>/import-tkb/', dangky_views.dk_import_tkb, name='dk_import_tkb'),
    path('admin/dang-ky-lop/<int:did>/mo-dong/', dangky_views.dk_mo_dong, name='dk_mo_dong'),
    path('admin/dang-ky-lop/<int:did>/delete/', dangky_views.dk_dot_delete, name='dk_dot_delete'),
    path('admin/dang-ky-lop/<int:did>/export/', dangky_views.dk_xuat, name='dk_xuat'),
    path('admin/dang-ky-lop/<int:did>/si-so.json', dangky_views.dk_si_so, name='dk_si_so'),
    path('admin/dang-ky-lop/<int:did>/sinh-vien/<int:sid>/edit/', dangky_views.dk_sv_edit, name='dk_sv_edit'),
    path('admin/dang-ky-lop/<int:did>/sinh-vien/<int:sid>/delete/', dangky_views.dk_sv_delete, name='dk_sv_delete'),
    path('admin/dang-ky-lop/<int:did>/sinh-vien/<int:sid>/doi-nhom/', dangky_views.dk_doi_nhom, name='dk_doi_nhom'),
    path('admin/dang-ky-lop/<int:did>/sinh-vien/<int:sid>/go-nhom/', dangky_views.dk_go_nhom, name='dk_go_nhom'),
    path('admin/dang-ky-lop/<int:did>/sinh-vien/them/', dangky_views.dk_sv_them, name='dk_sv_them'),
    path('admin/dang-ky-lop/<int:did>/nhom-moi/', dangky_views.dk_nhom_editor, name='dk_nhom_moi'),
    path('admin/dang-ky-lop/<int:did>/nhom/<int:gid>/editor/', dangky_views.dk_nhom_editor, name='dk_nhom_editor'),
    path('admin/dang-ky-lop/<int:did>/ket-thuc-phan-lop/', dangky_views.dk_ket_thuc, name='dk_ket_thuc'),
    path('admin/dang-ky-lop/<int:did>/de-xuat/', dangky_views.dk_de_xuat, name='dk_de_xuat'),
    path('admin/dang-ky-lop/<int:did>/de-xuat/<int:rid>/', dangky_views.dk_de_xuat_duyet, name='dk_de_xuat_duyet'),
    path('admin/ngay-nghi/', dangky_views.dk_ngay_nghi, name='dk_ngay_nghi'),
    # Đăng ký lớp bồi dưỡng CĐR (Tin học, Ngoại ngữ): cấu hình, đối soát, phân lớp
    path('admin/lop-boi-duong-cdr/', boiduong_views.bd_dang_ky, name='bd_dang_ky'),
    path('admin/lop-boi-duong-cdr/cau-hinh/<str:loai>/', boiduong_views.bd_cau_hinh, name='bd_cau_hinh'),
    path('admin/lop-boi-duong-cdr/cau-hoi/<str:loai>/', boiduong_views.bd_cau_hoi, name='bd_cau_hoi'),
    path('admin/lop-boi-duong-cdr/them/', boiduong_views.bd_them, name='bd_them'),
    path('admin/lop-boi-duong-cdr/xuat/', boiduong_views.bd_xuat, name='bd_xuat'),
    path('admin/lop-boi-duong-cdr/doi-soat/', boiduong_views.bd_doi_soat, name='bd_doi_soat'),
    path('admin/lop-boi-duong-cdr/doi-soat/xac-nhan/', boiduong_views.bd_doi_soat_xac_nhan, name='bd_doi_soat_xac_nhan'),
    path('admin/lop-boi-duong-cdr/trang-thai/', boiduong_views.bd_trang_thai, name='bd_trang_thai'),
    path('admin/lop-boi-duong-cdr/tai-khoan/', boiduong_views.bd_tai_khoan, name='bd_tai_khoan'),
    path('admin/lop-boi-duong-cdr/sao-ke/', boiduong_views.bd_sao_ke, name='bd_sao_ke'),
    path('admin/lop-boi-duong-cdr/sao-ke/xac-nhan/', boiduong_views.bd_sao_ke_xac_nhan, name='bd_sao_ke_xac_nhan'),
    path('admin/lop-boi-duong-cdr/phan-lop/', boiduong_views.bd_phan_lop, name='bd_phan_lop'),
    # Đăng ký nhận chứng nhận Tin học, Ngoại ngữ
    path('admin/dang-ky-chung-nhan/', chungnhan_views.cn_dang_ky, name='cn_dang_ky'),
    path('admin/dang-ky-chung-nhan/cau-hinh/', chungnhan_views.cn_cau_hinh, name='cn_cau_hinh'),
    path('admin/dang-ky-chung-nhan/cau-hoi/', chungnhan_views.cn_cau_hoi, name='cn_cau_hoi'),
    path('admin/dang-ky-chung-nhan/them/', chungnhan_views.cn_them, name='cn_them'),
    path('admin/dang-ky-chung-nhan/trang-thai/', chungnhan_views.cn_trang_thai, name='cn_trang_thai'),
    path('admin/dang-ky-chung-nhan/xuat/', chungnhan_views.cn_xuat, name='cn_xuat'),
    # Đăng ký dự thi CĐR (lệ phí, VietQR, đối chiếu sao kê, hoàn lệ phí)
    path('admin/dang-ky-thi/', dangkythi_views.dkt_dang_ky, name='dkt_dang_ky'),
    path('admin/dang-ky-thi/tai-khoan/', dangkythi_views.dkt_tai_khoan, name='dkt_tai_khoan'),
    path('admin/dang-ky-thi/trang-thai/', dangkythi_views.dkt_trang_thai, name='dkt_trang_thai'),
    path('admin/dang-ky-thi/dang-ky/<int:dk_id>/hinh-thuc/', dangkythi_views.dkt_hinh_thuc, name='dkt_hinh_thuc'),
    path('admin/dang-ky-thi/sao-ke/', dangkythi_views.dkt_sao_ke, name='dkt_sao_ke'),
    path('admin/dang-ky-thi/sao-ke/xac-nhan/', dangkythi_views.dkt_sao_ke_xac_nhan, name='dkt_sao_ke_xac_nhan'),
    path('admin/dang-ky-thi/doi-soat/xac-nhan/', dangkythi_views.dkt_doi_soat_xac_nhan, name='dkt_doi_soat_xac_nhan'),
    path('admin/dang-ky-thi/hoan-tien/xuat/', dangkythi_views.dkt_xuat_hoan, name='dkt_xuat_hoan'),
    path('admin/dang-ky-thi/<int:dot_id>/cau-hinh/', dangkythi_views.dkt_cau_hinh, name='dkt_cau_hinh'),
    path('admin/dang-ky-thi/<int:dot_id>/cau-hoi/', dangkythi_views.dkt_cau_hoi, name='dkt_cau_hoi'),
    path('admin/dang-ky-thi/<int:dot_id>/them/', dangkythi_views.dkt_them, name='dkt_them'),
    path('admin/dang-ky-thi/<int:dot_id>/xuat/', dangkythi_views.dkt_xuat, name='dkt_xuat'),
    path('admin/dang-ky-thi/<int:dot_id>/doi-soat/', dangkythi_views.dkt_doi_soat, name='dkt_doi_soat'),
    path('admin/dang-ky-lop/<int:did>/nhom/<int:gid>/si-so/', dangky_views.dk_nhom_si_so, name='dk_nhom_si_so'),
    path('admin/dang-ky-lop/<int:did>/nhom/<int:gid>/export/', dangky_views.dk_xuat_nhom, name='dk_xuat_nhom'),
    path('admin/dang-ky-lop/<int:did>/nhom/<int:gid>/lich/add/', dangky_views.dk_lich_them, name='dk_lich_them'),
    path('admin/dang-ky-lop/<int:did>/nhom/<int:gid>/lich/<int:lid>/edit/', dangky_views.dk_lich_sua, name='dk_lich_sua'),
    path('admin/dang-ky-lop/<int:did>/nhom/<int:gid>/lich/<int:lid>/delete/', dangky_views.dk_lich_xoa, name='dk_lich_xoa'),
    path('admin/export-chua-dat-chuan/', gateway_views.export_chua_dat_chuan, name='export_chua_dat_chuan'),

    # Import sinh viên vào l?p & schedule
    path('admin/classes/<int:pk>/import-students/', gateway_views.import_class_students, name='import_class_students'),
    path('admin/classes/import-schedule/', gateway_views.import_class_schedule, name='import_class_schedule'),

    # Portal students
    path('doi-mat-khau/', account_views.doi_mat_khau, name='doi_mat_khau'),
    path('', include('gateway.portal_urls')),
    path('oauth/', include('social_django.urls', namespace='social')),
    path('sau-dang-nhap/', gateway_views.sau_dang_nhap, name='sau_dang_nhap'),

    # C?p nh?t h? so (portal)
    path('cap-nhat-ho-so/', gateway_views.cap_nhat_ho_so, name='cap_nhat_ho_so'),

    # Redirect /admin/ v? dashboard
    path('admin/', lambda request: redirect('/admin/dashboard/')),

    # Xu?t b?ng di?m, g?i email, duy?t ch?ng ch?, duy?t dang ký
    path('admin/dot-thi/<int:pk>/export/', gateway_views.export_bang_diem, name='export_bang_diem'),
    path('admin/thongbao/<int:pk>/send-email/', gateway_views.mofi_thongbao_send_email, name='mofi_thongbao_send_email'),
    path('admin/cert/<int:pk>/verify/', cert_views.verify_certificate, name='cert_verify'),
    path('admin/cert/<int:pk>/file/', cert_views.cert_file, name='cert_file'),
    path('admin/registration/<int:pk>/approve/', gateway_views.registration_approve, name='registration_approve'),

    # Thêm ch?ng ch? & di?m cho sinh viên (admin)
    path('admin/student/<int:student_id>/quick-add-cert/', cert_views.quick_add_chung_chi, name='quick_add_chung_chi'),
    path('admin/student/<int:student_id>/quick-add-score/', gateway_views.quick_add_diem, name='quick_add_diem'),

    # Profile (admin)
    path('admin/profile/', gateway_views.admin_profile, name='admin_profile'),
    path('profile/update/', gateway_views.profile_update, name='profile_update'),
    path('profile/password/', gateway_views.profile_change_password, name='profile_change_password'),
    path('profile/avatar/', gateway_views.profile_upload_avatar, name='profile_upload_avatar'),
]

# /media/: KHÔNG phục vụ cả thư mục (trong đó có minh chứng chứng chỉ, tệp yêu cầu hỗ trợ…). Chỉ ảnh công khai
# và ảnh đại diện (cần đăng nhập) đi qua view kiểm tra; chạy cả khi DEBUG=False (production).
urlpatterns += [re_path(r'^media/(?P<path>.+)$', cms_views.media_an_toan, name='media_an_toan')]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)