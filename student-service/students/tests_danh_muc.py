"""Danh mục Khóa học, Học kỳ (thuyết minh Nội dung 4: quản trị danh mục khoa, lớp, ngành, khóa học, học kỳ...).
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test students.tests_danh_muc"""
from datetime import date

from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from .models import HocKy, Khoa, KhoaHoc, SinhVien
from .tests import token
from .utils.import_utils import ensure_student
from .views import hoc_ky_hien_tai


class KhoaHocTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=token('admin'))

    def test_them_kiem_tra_quy_uoc_va_dem_sinh_vien(self):
        r = self.api.post('/api/khoa-hoc/', {'ma': 'k68', 'nam_nhap_hoc': 2023, 'nam_tot_nghiep_du_kien': 2027},
                          format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()['ma'], r.json()['tien_to_mssv']), ('K68', '23'))
        r = self.api.post('/api/khoa-hoc/', {'ma': 'K69', 'nam_nhap_hoc': 2025}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('K69 ứng với năm nhập học 2024', str(r.json()))
        k = Khoa.objects.create(ma_khoa='105', ten_khoa='CNTT')
        SinhVien.objects.create(ma_sv='2321050001', ho_ten='SV A', khoa=k, khoa_hoc='K68', nam_nhap_hoc=2023)
        lst = self.api.get('/api/khoa-hoc/').json()
        self.assertEqual(lst[0]['so_sinh_vien'], 1)
        r = self.api.delete(f"/api/khoa-hoc/{lst[0]['id']}/")
        self.assertEqual(r.status_code, 400)
        self.assertIn('Còn 1 sinh viên', r.json()['detail'])

    def test_chi_quan_tri_duoc_sua_ai_cung_doc_duoc(self):
        self.api.credentials(HTTP_AUTHORIZATION=token('student'))
        self.assertIn(self.api.post('/api/khoa-hoc/', {'ma': 'K68', 'nam_nhap_hoc': 2023}, format='json').status_code,
                      (401, 403))
        self.assertEqual(APIClient().get('/api/khoa-hoc/').status_code, 200)

    def test_nhap_sinh_vien_lay_khoa_tu_danh_muc(self):
        sv = ensure_student('2321050002', 'Nguyễn Văn B')
        self.assertEqual((sv.khoa_hoc, sv.nam_nhap_hoc), ('K68', 2023))


class HocKyTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=token('admin'))

    def test_them_trung_va_dinh_dang_nam_hoc(self):
        r = self.api.post('/api/hoc-ky/', {'nam_hoc': '2026 – 2027', 'loai': 'HK2', 'ngay_bat_dau': '2027-01-18',
                                           'ngay_ket_thuc': '2027-06-06'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['ten'], 'Học kỳ 2 năm học 2026-2027')
        self.assertEqual(self.api.post('/api/hoc-ky/', {'nam_hoc': '2026-2027', 'loai': 'HK2'},
                                       format='json').status_code, 400)
        self.assertEqual(self.api.post('/api/hoc-ky/', {'nam_hoc': '2026-2028', 'loai': 'HK1'},
                                       format='json').status_code, 400)
        r = self.api.post('/api/hoc-ky/', {'nam_hoc': '2026-2027', 'loai': 'HE', 'ngay_bat_dau': '2027-07-01',
                                           'ngay_ket_thuc': '2027-06-01'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_hoc_ky_hien_tai_theo_ngay_hoac_theo_thang(self):
        a = HocKy.objects.create(nam_hoc='2026-2027', loai='HK1', ngay_bat_dau=date(2026, 8, 17),
                                 ngay_ket_thuc=date(2027, 1, 10))
        b = HocKy.objects.create(nam_hoc='2026-2027', loai='HK2')
        rows = list(HocKy.objects.all())
        self.assertEqual(hoc_ky_hien_tai(rows, date(2026, 12, 31)), a)
        self.assertEqual(hoc_ky_hien_tai(rows, date(2027, 3, 1)), b)
        d = self.api.get('/api/hoc-ky/').json()
        self.assertEqual([x['loai'] for x in d], ['HK2', 'HK1'])       # mới nhất trước, HK1 < HK2 < hè

    def test_seed_them_khoa_va_hoc_ky_khong_ghi_de(self):
        KhoaHoc.objects.create(ma='K68', nam_nhap_hoc=2023, ghi_chu='Cán bộ đã sửa')
        call_command('seed_khoa_nganh_humg', stdout=open('/dev/null', 'w'))
        self.assertEqual(KhoaHoc.objects.get(ma='K68').ghi_chu, 'Cán bộ đã sửa')
        self.assertGreaterEqual(KhoaHoc.objects.count(), 10)
        self.assertEqual(HocKy.objects.count(), 9)
