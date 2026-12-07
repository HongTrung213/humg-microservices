"""
Kiểm thử Exam Service: điểm đạt theo môn, ngày QĐ công nhận (hiệu lực 60 tháng), phân quyền.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test exams
"""
from datetime import date
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from .models import DotThi, LichSuThi, tinh_ket_qua_dat


def bearer(role, **claims):
    t = AccessToken()
    t['user_id'] = 1
    t['role'] = role
    for k, v in claims.items():
        t[k] = v
    return f'Bearer {t}'


class DiemDatTests(TestCase):
    def test_nguong_diem(self):
        self.assertTrue(tinh_ket_qua_dat('CDR_NGOAI_NGU', 90, '', ''))
        self.assertFalse(tinh_ket_qua_dat('CDR_NGOAI_NGU', 89.5, '', ''))
        self.assertTrue(tinh_ket_qua_dat('CDR_TIN_HOC', 50, '', ''))
        self.assertFalse(tinh_ket_qua_dat('CDR_TIN_HOC', 49, '', ''))
        self.assertTrue(tinh_ket_qua_dat('TA_DAU_VAO', 50, '', ''))
        self.assertFalse(tinh_ket_qua_dat('CDR_TIN_HOC', None, '', ''))

    def test_diem_dat_cua_dot_ghi_de_mac_dinh(self):
        self.assertFalse(tinh_ket_qua_dat('CDR_NGOAI_NGU', 85, diem_dat=None))
        self.assertTrue(tinh_ket_qua_dat('CDR_NGOAI_NGU', 85, diem_dat=80))
        self.assertFalse(tinh_ket_qua_dat('CDR_TIN_HOC', 55, diem_dat=60))


class DotThiApiTests(TestCase):
    def setUp(self):
        self.c = APIClient()

    def test_ngay_qd_cong_nhan_va_ket_qua(self):
        self.c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        dot = DotThi.objects.create(ma_dot='NN-1-2627', ten_dot='CĐR NN Đợt 1', loai='CDR_NN',
                                    ngay_bat_dau=date(2026, 10, 1), ngay_ket_thuc=date(2026, 10, 5))
        r = self.c.patch(f'/api/dotthi/{dot.id}/', {'so_qd_cong_nhan': '123/QĐ-MĐC', 'ngay_qd_cong_nhan': '2026-10-20'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['ngay_qd_cong_nhan'], '2026-10-20')
        ls = LichSuThi.objects.create(sinh_vien_id=1, dot_thi=dot, mon_thi='CDR_NGOAI_NGU', diem_tong=91)
        self.assertTrue(ls.ket_qua_dat)

    def test_diem_dat_rieng_cua_dot(self):
        self.c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        dot = DotThi.objects.create(ma_dot='NN-2-2627', ten_dot='CĐR NN Đợt 2', loai='CDR_NN',
                                    ngay_bat_dau=date(2026, 11, 1), ngay_ket_thuc=date(2026, 11, 5))
        r = self.c.patch(f'/api/dotthi/{dot.id}/', {'diem_dat': 85}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        dot.refresh_from_db()
        ls = LichSuThi.objects.create(sinh_vien_id=2, dot_thi=dot, mon_thi='CDR_NGOAI_NGU', diem_tong=86)
        self.assertTrue(ls.ket_qua_dat)

    def test_cong_khai_doc_dot_thi_nhung_khong_sua(self):
        self.assertEqual(self.c.get('/api/dotthi/').status_code, 200)
        self.assertIn(self.c.post('/api/dotthi/', {}, format='json').status_code, (401, 403))
        self.assertIn(self.c.get('/api/lichsuthi/').status_code, (401, 403))
        self.c.credentials(HTTP_AUTHORIZATION=bearer('khoa'))
        self.assertEqual(self.c.get('/api/lichsuthi/').status_code, 200)
        self.assertEqual(self.c.post('/api/dotthi/', {}, format='json').status_code, 403)


class PhamViTests(TestCase):
    """Cán bộ khoa / CVHT chỉ thấy điểm thi, bảo lưu của SV trong phạm vi (hỏi Student Service)."""

    def setUp(self):
        from . import authentication
        authentication._PV_CACHE.clear()
        dot = DotThi.objects.create(ma_dot='NN-PV', ten_dot='Đợt PV', loai='CDR_NN',
                                    ngay_bat_dau=date(2026, 1, 1), ngay_ket_thuc=date(2026, 1, 2))
        for sv in (1, 2, 3):
            LichSuThi.objects.create(sinh_vien_id=sv, dot_thi=dot, mon_thi='CDR_NGOAI_NGU', diem_tong=80)
        self.c = APIClient()

    def ids(self, tok):
        self.c.credentials(HTTP_AUTHORIZATION=tok)
        return sorted(x['sinh_vien_id'] for x in self.c.get('/api/lichsuthi/').json())

    @mock.patch('requests.get')
    def test_cvht_chi_thay_lop_phu_trach(self, get):
        get.return_value = mock.Mock(status_code=200, json=lambda: {'ids': [2]})
        self.assertEqual(self.ids(bearer('teacher', lops=['CNTT66A'])), [2])
        self.assertIn('/sinhvien/pham-vi-ids/', get.call_args.args[0])

    @mock.patch('requests.get', side_effect=OSError('down'))
    def test_loi_ket_noi_thi_chan(self, get):
        self.assertEqual(self.ids(bearer('khoa', khoa_id=5)), [])

    @mock.patch('requests.get')
    def test_toan_truong_khong_hoi(self, get):
        self.assertEqual(self.ids(bearer('staff')), [1, 2, 3])
        get.assert_not_called()
