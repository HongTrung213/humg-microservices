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
