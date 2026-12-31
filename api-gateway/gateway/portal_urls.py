from django.urls import path
from . import views as gateway_views
from . import support_views
from . import cert_views
from . import cms_views
from . import dangky_views
from . import boiduong_views
from . import chungnhan_views
from . import dangkythi_views

app_name = 'students'

urlpatterns = [
    # Trang chính
    path('', gateway_views.home, name='home'),
    path('dashboard/', gateway_views.student_dashboard, name='dashboard'),
    path('tra-cuu/', gateway_views.tra_cuu, name='tra_cuu'),
    path('dang-nhap/', gateway_views.dang_nhap, name='dang_nhap'),
    path('quen-mat-khau/', gateway_views.quen_mat_khau, name='quen_mat_khau'),
    path('dang-xuat/', gateway_views.dang_xuat, name='dang_xuat'),

    # Quy chế - Văn bản
    path('quy-che/', cms_views.quy_che_list, name='quy_che_list'),
    path('quy-che/<slug:slug>/', cms_views.quy_che_detail, name='quy_che_detail'),
    path('quy-che/<slug:slug>/tep-goc/', cms_views.quy_che_tep_goc, name='quy_che_tep_goc'),

    # Chứng chỉ
    path('nop-chung-chi/', cert_views.nop_chung_chi, name='nop_chung_chi'),
    path('cert/add/', cert_views.quick_add_cert_portal, name='quick_add_cert_portal'),
    path('chung-chi/<int:pk>/file/', cert_views.cert_file_sv, name='cert_file_sv'),
    path('cert/<int:cert_id>/delete/', gateway_views.student_delete_cert, name='student_delete_cert'),

    # Tin tức / CMS
    path('tin-tuc/', cms_views.post_list_portal, name='post_list'),
    path('tin-tuc/danh-muc/<slug:slug>/', cms_views.post_list_by_category, name='post_list_by_category'),
    path('tin-tuc/tep/<int:tid>/xem/', cms_views.tep_xem, name='tep_xem'),
    path('tin-tuc/tep/<int:tid>/tai/', cms_views.tep_tai, name='tep_tai'),
    path('tin-tuc/<slug:slug>/', cms_views.post_detail, name='post_detail'),
    path('tin-tuc/<slug:slug>/chia-se/', cms_views.post_chia_se, name='post_chia_se'),

    # Lớp bồi dưỡng
    path('danh-sach-lop/', gateway_views.danh_sach_lop, name='danh_sach_lop'),

    # Đăng ký lớp TĐNN theo đợt (bắt buộc đăng nhập)
    path('dang-ky-lop-tdnn/', dangky_views.sv_dk_list, name='dk_list'),
    path('dang-ky-lop-tdnn/<int:did>/', dangky_views.sv_dk_dot, name='dk_dot'),
    path('dang-ky-lop-tdnn/<int:did>/chon-nhom/', dangky_views.sv_dk_chon, name='dk_chon'),
    path('dang-ky-lop-tdnn/<int:did>/si-so/', dangky_views.sv_dk_si_so, name='dk_si_so'),
    path('dang-ky-lop-tdnn/<int:did>/de-xuat/', dangky_views.sv_dk_de_xuat, name='dk_de_xuat'),

    # Đăng ký lớp bồi dưỡng CĐR (bắt buộc đăng nhập)
    path('dang-ky-lop-boi-duong/', boiduong_views.sv_bd, name='bd'),
    path('dang-ky-lop-boi-duong/<int:dk_id>/huy/', boiduong_views.sv_bd_huy, name='bd_huy'),

    # Đăng ký nhận chứng nhận Tin học, Ngoại ngữ (bắt buộc đăng nhập)
    path('dang-ky-chung-nhan/', chungnhan_views.sv_cn, name='cn'),
    path('dang-ky-chung-nhan/<int:dk_id>/huy/', chungnhan_views.sv_cn_huy, name='cn_huy'),

    # Đăng ký thi chuẩn đầu ra (bắt buộc đăng nhập)
    path('dang-ky-thi-cdr/', dangkythi_views.sv_dkt, name='dkt'),
    path('dang-ky-thi-cdr/<int:dk_id>/huy/', dangkythi_views.sv_dkt_huy, name='dkt_huy'),

    # Lịch thi
    path('lich-thi/', gateway_views.lich_thi, name='lich_thi'),

    # Yêu cầu hỗ trợ
    path('yeu-cau-ho-tro/', support_views.yeu_cau_ho_tro, name='yeu_cau_ho_tro'),
    path('yeu-cau-ho-tro/<int:pk>/', support_views.yeu_cau_chi_tiet_sv, name='yeu_cau_chi_tiet'),
    path('yeu-cau-ho-tro/<int:pk>/tep/', support_views.yeu_cau_tep_sv, name='yeu_cau_tep'),
    path('yeu-cau-ho-tro/<int:pk>/tep/<int:ph_id>/', support_views.yeu_cau_tep_sv, name='yeu_cau_tep_ph'),

    # Profile
    path('dashboard/profile/', gateway_views.student_profile, name='student_profile'),
]