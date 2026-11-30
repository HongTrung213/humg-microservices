"""
Kiểm thử Certificate Service theo QĐ 1763/2026: phải xác thực trước khi công nhận,
không công nhận bản Home Edition, chứng chỉ cấp trước ngày được công nhận, danh mục đồng bộ Phụ lục 2.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test certificates
"""
from datetime import date
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from .models import ChungChi, DanhMucChungChi


def bearer(role='staff', **claims):
    t = AccessToken()
    t['user_id'] = 1
    t['role'] = role
    for k, v in claims.items():
        t[k] = v
    return f'Bearer {t}'


class DanhMucQD1763Tests(TestCase):
    def test_danh_muc_dong_bo_phu_luc_2(self):
        ma = set(DanhMucChungChi.objects.filter(is_active=True).values_list('ma_danh_muc', flat=True))
        for m in ('IELTS-5.5', 'VSTEP-B1', 'TOEIC2-450', 'LC-ESOL-B3', 'VEPT-B3', 'HSK-3', 'BANG-CN-ANH', 'UDCNTT-CB'):
            self.assertIn(m, ma)
        self.assertFalse(DanhMucChungChi.objects.get(ma_danh_muc='UDCNTT-NC').is_active)
        self.assertEqual(DanhMucChungChi.objects.get(ma_danh_muc='TOEIC2-450').khoa_den, 68)
        self.assertEqual(DanhMucChungChi.objects.get(ma_danh_muc='LC-ESOL-B3').cong_nhan_tu, date(2026, 5, 29))
        self.assertTrue(DanhMucChungChi.objects.get(ma_danh_muc='BANG-CN-ANH').vo_thoi_han)

    def test_loc_theo_khoa(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=bearer())
        k69 = {d['ma_danh_muc'] for d in c.get('/api/danhmuc/?is_active=true&khoa=69').json()}
        k66 = {d['ma_danh_muc'] for d in c.get('/api/danhmuc/?is_active=true&khoa=66').json()}
        self.assertIn('TOEIC2-450', k66)
        self.assertNotIn('TOEIC2-450', k69)
        self.assertIn('TOEIC-450', k69)


class XacThucChungChiTests(TestCase):
    def setUp(self):
        self.c = APIClient()
        self.c.credentials(HTTP_AUTHORIZATION=bearer())
        self.ielts = DanhMucChungChi.objects.get(ma_danh_muc='IELTS-5.5')
        self.lc = DanhMucChungChi.objects.get(ma_danh_muc='LC-ESOL-B3')

    def tao(self, **kw):
        data = {'sinh_vien_id': 1, 'danh_muc_id': self.ielts.id, 'so_chung_chi': 'T-001',
                'ngay_cap': '2026-06-10', 'diem_so': 6.0}
        data.update(kw)
        return self.c.post('/api/chungchi/', data, format='json')

    def test_nop_cho_duyet_khong_can_xac_thuc(self):
        r = self.tao()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['trang_thai'], 'CHO')

    def test_cong_nhan_bat_buoc_xac_thuc(self):
        r = self.tao(trang_thai='DAT')
        self.assertEqual(r.status_code, 400)
        self.assertIn('xác thực', r.content.decode())
        r = self.tao(trang_thai='DAT', hinh_thuc_xac_thuc='TRA_CUU', ma_tra_cuu='TRF-1')
        self.assertEqual(r.status_code, 201, r.content)
        cc = ChungChi.objects.get(pk=r.json()['id'])
        self.assertTrue(cc.da_xet_duyet)
        self.assertIsNotNone(cc.ngay_xac_thuc)

    def test_duyet_sau_khi_nop(self):
        cid = self.tao().json()['id']
        self.assertEqual(self.c.patch(f'/api/chungchi/{cid}/', {'trang_thai': 'DAT'}, format='json').status_code, 400)
        r = self.c.patch(f'/api/chungchi/{cid}/', {'trang_thai': 'DAT', 'hinh_thuc_xac_thuc': 'MA_QR'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)

    def test_khong_cong_nhan_home_edition(self):
        r = self.tao(trang_thai='DAT', hinh_thuc_xac_thuc='TRA_CUU', hinh_thuc_thi='TOEFL iBT Home Edition')
        self.assertEqual(r.status_code, 400)

    def test_cap_truoc_ngay_duoc_cong_nhan(self):
        r = self.tao(danh_muc_id=self.lc.id, ngay_cap='2026-03-01', trang_thai='DAT', hinh_thuc_xac_thuc='TRA_CUU')
        self.assertEqual(r.status_code, 400)
        r = self.tao(danh_muc_id=self.lc.id, so_chung_chi='T-002', ngay_cap='2026-06-01',
                     trang_thai='DAT', hinh_thuc_xac_thuc='TRA_CUU')
        self.assertEqual(r.status_code, 201, r.content)

    def test_can_dang_nhap(self):
        self.c.credentials()
        self.assertIn(self.c.get('/api/chungchi/').status_code, (401, 403))


class PhamViChungChiTests(TestCase):
    def setUp(self):
        from . import authentication
        authentication._PV_CACHE.clear()
        dm = DanhMucChungChi.objects.get(ma_danh_muc='IELTS-5.5')
        for sv in (1, 2):
            ChungChi.objects.create(sinh_vien_id=sv, danh_muc=dm, so_chung_chi=f'PV-{sv}', ngay_cap=date(2026, 6, 1))
        self.c = APIClient()

    @mock.patch('requests.get')
    def test_can_bo_khoa_chi_thay_sv_cua_khoa(self, get):
        get.return_value = mock.Mock(status_code=200, json=lambda: {'ids': [1]})
        self.c.credentials(HTTP_AUTHORIZATION=bearer('khoa', khoa_id=3))
        self.assertEqual([x['sinh_vien_id'] for x in self.c.get('/api/chungchi/').json()], [1])
        cc2 = ChungChi.objects.get(sinh_vien_id=2)
        self.assertEqual(self.c.get(f'/api/chungchi/{cc2.id}/').status_code, 404)
