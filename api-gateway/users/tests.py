"""
Kiểm thử Gateway: phân quyền theo vai trò, đăng nhập Microsoft 365, nhật ký hệ thống.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users
"""
from unittest import mock

from django.contrib.auth.models import AnonymousUser, User
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

from gateway import ms_auth
from gateway.access import admin_required, backoffice_required, superadmin_required, vai_tro
from gateway.views import _mint_user_token
from users.models import NhatKyHeThong, UserProfile


def make_user(username, role, **profile):
    u = User.objects.create_user(username=username, password='Test@12345', email=f'{username}@humg.edu.vn')
    p, _ = UserProfile.objects.get_or_create(user=u)
    p.role = role
    for k, v in profile.items():
        setattr(p, k, v)
    p.save()
    return User.objects.get(pk=u.pk)


class AccessTests(TestCase):
    def setUp(self):
        self.rf = RequestFactory()
        self.view = lambda request: HttpResponse('ok')

    def call(self, deco, user):
        req = self.rf.get('/admin/x/')
        req.user = user
        try:
            return deco(self.view)(req).status_code
        except PermissionDenied:
            return 403

    def test_ma_tran_quyen(self):
        users = {r: make_user(r, r) for r in ('admin', 'staff', 'teacher', 'khoa', 'phong_dt', 'ctsv', 'student')}
        expect = {
            superadmin_required: {'admin'},
            admin_required: {'admin', 'staff'},
            backoffice_required: {'admin', 'staff', 'teacher', 'khoa', 'phong_dt', 'ctsv'},
        }
        for deco, ok in expect.items():
            for role, u in users.items():
                self.assertEqual(self.call(deco, u), 200 if role in ok else 403, f'{deco} {role}')
        self.assertEqual(self.call(backoffice_required, AnonymousUser()), 302)

    def test_superuser_la_admin(self):
        su = User.objects.create_superuser('root', 'r@x.vn', 'x')
        self.assertEqual(vai_tro(su), 'admin')

    def test_token_mang_pham_vi(self):
        u = make_user('cb_khoa', 'khoa', khoa_id=5)
        t = _mint_user_token(u).access_token
        self.assertEqual((t['role'], t['khoa_id']), ('khoa', 5))
        u2 = make_user('cvht', 'teacher', lop_phu_trach='A1, B2')
        self.assertEqual(_mint_user_token(u2).access_token['lops'], ['A1', 'B2'])


class UserAdminTests(TestCase):
    def test_doi_vai_tro_va_pham_vi_duoc_luu(self):
        make_user('ad', 'admin')
        u = make_user('nv', 'student')
        self.client.login(username='ad', password='Test@12345')
        with mock.patch('gateway.views._cached_get_json', return_value=[{'id': 5, 'ten_khoa': 'Khoa Mỏ'}]):
            r = self.client.post(f'/admin/users/{u.pk}/edit/', {'username': 'nv', 'email': 'nv@humg.edu.vn',
                                                                 'role': 'khoa', 'khoa_id': '5', 'is_active': 'on'})
        self.assertEqual(r.status_code, 302)
        p = UserProfile.objects.get(user=u)
        self.assertEqual((p.role, p.khoa_id, p.ten_khoa), ('khoa', 5, 'Khoa Mỏ'))
        self.assertTrue(User.objects.get(pk=u.pk).is_staff)


class MicrosoftLoginTests(TestCase):
    backend = mock.Mock()

    def test_mssv_tu_email(self):
        self.assertEqual(ms_auth.mssv_tu_email('2121050001@student.humg.edu.vn'), '2121050001')
        self.assertEqual(ms_auth.mssv_tu_email('abc@student.humg.edu.vn', {'employeeId': '2221050009'}), '2221050009')
        self.assertEqual(ms_auth.mssv_tu_email('abc@student.humg.edu.vn'), '')

    def test_sinh_vien_moi_va_cu(self):
        out = ms_auth.phan_loai_tai_khoan(self.backend, {'email': '2121050001@student.humg.edu.vn'}, {})
        self.assertEqual((out['ma_sv'], out['username'], out['la_sinh_vien']), ('2121050001', '2121050001', True))
        self.assertNotIn('user', out)
        u = User.objects.create_user('2121050001')
        out = ms_auth.phan_loai_tai_khoan(self.backend, {'email': '2121050001@student.humg.edu.vn'}, {})
        self.assertEqual(out['user'], u)

    def test_can_bo_phai_duoc_cap_truoc(self):
        with self.assertRaises(ms_auth.AuthForbidden):
            ms_auth.phan_loai_tai_khoan(self.backend, {'email': 'gv@humg.edu.vn'}, {})
        u = make_user('gv', 'teacher')
        out = ms_auth.phan_loai_tai_khoan(self.backend, {'email': 'GV@humg.edu.vn'}, {})
        self.assertEqual(out['user'], u)

    def test_domain_la_bi_chan(self):
        with self.assertRaises(ms_auth.AuthForbidden):
            ms_auth.phan_loai_tai_khoan(self.backend, {'email': 'a@gmail.com'}, {})

    @mock.patch('gateway.ms_auth.requests')
    def test_dong_bo_tao_ho_so_toi_thieu(self, req):
        req.RequestException = Exception
        req.get.side_effect = [mock.Mock(status_code=200, json=lambda: []),
                               mock.Mock(status_code=200, json=lambda: [{'id': 99}])]
        u = User.objects.create_user('2121050002')
        strategy = mock.Mock(request=None)
        ms_auth.dong_bo_ho_so(strategy, None, user=u, response={'displayName': 'Nguyễn A'},
                              details={'email': '2121050002@student.humg.edu.vn'}, la_sinh_vien=True,
                              ma_sv='2121050002', is_new=True)
        req.post.assert_called_once()
        self.assertEqual(req.post.call_args.kwargs['json']['students'][0]['ho_ten'], 'Nguyễn A')
        req.patch.assert_called_once()
        self.assertEqual(req.patch.call_args.kwargs['json'], {'xac_minh': False})
        p = UserProfile.objects.get(user=u)
        self.assertEqual((p.role, p.ma_sv, p.dang_nhap_microsoft), ('student', '2121050002', True))


class AuditTests(TestCase):
    def test_dang_nhap_sai_va_dung_duoc_ghi(self):
        make_user('cb', 'staff')
        self.client.post('/dang-nhap/', {'mssv': 'cb', 'password': 'sai'})
        self.assertTrue(NhatKyHeThong.objects.filter(hanh_dong='login_failed').exists())
        self.client.post('/dang-nhap/', {'mssv': 'cb', 'password': 'Test@12345'})
        self.assertTrue(NhatKyHeThong.objects.filter(hanh_dong='login', username='cb').exists())

    def test_bi_tu_choi_duoc_ghi_va_an_mat_khau(self):
        make_user('sv1', 'student')
        self.client.login(username='sv1', password='Test@12345')
        self.client.get('/admin/users/')
        self.assertTrue(NhatKyHeThong.objects.filter(hanh_dong='denied', username='sv1').exists())
        make_user('ad', 'admin')
        self.client.login(username='ad', password='Test@12345')
        with mock.patch('gateway.views._cached_get_json', return_value=[]):
            self.client.post('/profile/password/', {'old_password': 'Test@12345', 'new_password1': 'Ab#123456789x',
                                                    'new_password2': 'Ab#123456789x'})
        log = NhatKyHeThong.objects.filter(username='ad', duong_dan='/profile/password/').first()
        self.assertIsNotNone(log)
        self.assertNotIn('Ab#123456789x', log.chi_tiet)


class BaoMatDangNhapTests(TestCase):
    """Mật khẩu yếu phải đổi, khoá tạm khi sai nhiều lần, mật khẩu tạm của quản trị, quyền sở hữu chứng chỉ."""

    def tao(self, username, role, password):
        u = make_user(username, role)
        u.set_password(password)
        u.save()
        return u

    def test_mat_khau_yeu_bi_bat_doi(self):
        self.tao('2521050285', 'student', '123456')
        r = self.client.post('/dang-nhap/', {'mssv': '2521050285', 'password': '123456'})
        self.assertTrue(r['Location'].startswith('/doi-mat-khau/'))
        self.assertTrue(UserProfile.objects.get(user__username='2521050285').phai_doi_mat_khau)
        r = self.client.get('/dashboard/')                         # chưa đổi thì không vào được trang khác
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r['Location'].startswith('/doi-mat-khau/'))
        self.assertEqual(self.client.get('/doi-mat-khau/').status_code, 200)
        r = self.client.post('/doi-mat-khau/', {'old_password': '123456', 'new_password1': '98765432',
                                                'new_password2': '98765432'})
        self.assertEqual(r.status_code, 200)                       # mật khẩu mới toàn số -> bị từ chối
        self.assertTrue(UserProfile.objects.get(user__username='2521050285').phai_doi_mat_khau)
        r = self.client.post('/doi-mat-khau/', {'old_password': '123456', 'new_password1': 'Humg#Mo2026',
                                                'new_password2': 'Humg#Mo2026'})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(UserProfile.objects.get(user__username='2521050285').phai_doi_mat_khau)

    def test_admin_mat_khau_admin_cung_bi_bat_doi(self):
        self.tao('quantri', 'admin', 'admin')
        r = self.client.post('/dang-nhap/', {'mssv': 'quantri', 'password': 'admin'})
        self.assertTrue(r['Location'].startswith('/doi-mat-khau/'))
        self.assertEqual(self.client.get('/admin/users/').status_code, 302)

    def test_mat_khau_manh_vao_thang(self):
        self.tao('cb2', 'staff', 'Trung#Tam2026')
        r = self.client.post('/dang-nhap/', {'mssv': 'cb2', 'password': 'Trung#Tam2026'})
        self.assertNotIn('doi-mat-khau', r['Location'])

    def test_khoa_tam_sau_5_lan_sai(self):
        self.tao('cb3', 'staff', 'Trung#Tam2026')
        for _ in range(5):
            self.client.post('/dang-nhap/', {'mssv': 'cb3', 'password': 'sai'})
        r = self.client.post('/dang-nhap/', {'mssv': 'cb3', 'password': 'Trung#Tam2026'})   # đúng nhưng đang khoá
        self.assertEqual(r.status_code, 429)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertTrue(NhatKyHeThong.objects.filter(hanh_dong='login_locked').exists())

    def test_api_token_cung_bi_khoa(self):
        self.tao('cb4', 'staff', 'Trung#Tam2026')
        for _ in range(5):
            self.client.post('/api/token/', {'username': 'cb4', 'password': 'sai'})
        r = self.client.post('/api/token/', {'username': 'cb4', 'password': 'Trung#Tam2026'})
        self.assertEqual(r.status_code, 429)

    def test_quan_tri_dat_lai_mat_khau(self):
        self.tao('root2', 'admin', 'Quan#Tri2026')
        u = self.tao('cb5', 'staff', 'Trung#Tam2026')
        self.client.login(username='root2', password='Quan#Tri2026')
        with mock.patch('gateway.views._cached_get_json', return_value=[]):
            r = self.client.post(f'/admin/users/{u.pk}/reset-password/', follow=True)
        u.refresh_from_db()
        self.assertFalse(u.check_password('Trung#Tam2026'))
        self.assertTrue(u.profile.phai_doi_mat_khau)
        self.assertIn('Mật khẩu tạm', r.content.decode())
        self.assertTrue(NhatKyHeThong.objects.filter(hanh_dong='reset_password').exists())

    def test_tao_tai_khoan_cap_mat_khau_tam(self):
        self.tao('root3', 'admin', 'Quan#Tri2026')
        self.client.login(username='root3', password='Quan#Tri2026')
        with mock.patch('gateway.views._cached_get_json', return_value=[]):
            self.client.post('/admin/users/add/', {'username': 'moi1', 'is_active': 'on', 'role': 'staff'})
        u = User.objects.get(username='moi1')
        self.assertFalse(u.check_password('Humg@123456'))
        self.assertTrue(u.profile.phai_doi_mat_khau)

    def test_sinh_vien_khong_xoa_duoc_chung_chi_nguoi_khac(self):
        self.tao('2521050001', 'student', 'Sinh#Vien2026')
        self.client.login(username='2521050001', password='Sinh#Vien2026')
        cc_nguoi_khac = mock.Mock(status_code=200, json=lambda: {'id': 7, 'sinh_vien_id': 999, 'trang_thai': 'CHO'})
        with mock.patch('gateway.cert_views._sinh_vien_cua', return_value={'id': 1}), \
                mock.patch('gateway.views.call_api', return_value=cc_nguoi_khac) as api:
            r = self.client.post('/cert/7/delete/')
        self.assertEqual(r.status_code, 403)
        self.assertNotIn('DELETE', [c.args[1] for c in api.call_args_list])

    def test_sinh_vien_xoa_chung_chi_cua_minh_dang_cho(self):
        self.tao('2521050002', 'student', 'Sinh#Vien2026')
        self.client.login(username='2521050002', password='Sinh#Vien2026')
        cua_minh = mock.Mock(status_code=200, json=lambda: {'id': 8, 'sinh_vien_id': 1, 'trang_thai': 'CHO'})
        with mock.patch('gateway.cert_views._sinh_vien_cua', return_value={'id': 1}), \
                mock.patch('gateway.views.call_api', side_effect=[cua_minh, mock.Mock(status_code=204)]) as api:
            r = self.client.post('/cert/8/delete/')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(api.call_args_list[1].args[1], 'DELETE')

    def test_api_chuyen_tiep_chan_sinh_vien(self):
        self.tao('2521050003', 'student', 'Sinh#Vien2026')
        self.client.login(username='2521050003', password='Sinh#Vien2026')
        self.assertEqual(self.client.get('/api/students/sinhvien/').status_code, 403)
