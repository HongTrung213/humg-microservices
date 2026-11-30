from django.urls import path
from . import views as gateway_views
from . import support_views
from . import cert_views

app_name = 'students'

urlpatterns = [
    # Trang chính
    path('', gateway_views.home, name='home'),
    path('dashboard/', gateway_views.student_dashboard, name='dashboard'),
    path('tra-cuu/', gateway_views.tra_cuu, name='tra_cuu'),
    path('dang-nhap/', gateway_views.dang_nhap, name='dang_nhap'),
    path('dang-xuat/', gateway_views.dang_xuat, name='dang_xuat'),

    # Quy chế - Văn bản
    path('quy-che/', gateway_views.quy_che_list, name='quy_che_list'),
    path('quy-che/<slug:slug>/', gateway_views.quy_che_detail, name='quy_che_detail'),

    # Chứng chỉ
    path('nop-chung-chi/', cert_views.nop_chung_chi, name='nop_chung_chi'),
    path('cert/add/', cert_views.quick_add_cert_portal, name='quick_add_cert_portal'),
    path('chung-chi/<int:pk>/file/', cert_views.cert_file_sv, name='cert_file_sv'),
    path('cert/<int:cert_id>/delete/', gateway_views.student_delete_cert, name='student_delete_cert'),

    # Tin tức / CMS
    path('tin-tuc/', gateway_views.post_list_portal, name='post_list'),
    path('tin-tuc/<slug:slug>/', gateway_views.post_detail, name='post_detail'),
    path('tin-tuc/danh-muc/<slug:slug>/', gateway_views.post_list_by_category, name='post_list_by_category'),

    # Lớp bồi dưỡng
    path('danh-sach-lop/', gateway_views.danh_sach_lop, name='danh_sach_lop'),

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