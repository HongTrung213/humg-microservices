"""
Kiểm thử Report Service (hợp đồng API với Student Service được giả lập).
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test reports
"""
import io
from unittest import mock

import openpyxl
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

ROWS = [
    {'id': 1, 'ma_sv': '2121050001', 'ho_ten': 'A', 'lop': 'L1', 'khoa_hoc': 'K66', 'ten_khoa': 'CNTT', 'ten_nganh': 'KTPM',
     'email_truong': 'a@x', 'dat_nn': True, 'dat_th': True, 'dat_chuan_dau_ra': True, 'nhom': 'DAT', 'nguy_co': False,
     'muc_do': '', 'ly_do_nguy_co': [], 'nam_thu': 6, 'nam_cuoi': True, 'trang_thai_nn': 'DAT', 'trang_thai_th': 'DAT',
     'trang_thai_nn_label': 'Đạt', 'trang_thai_th_label': 'Đạt', 'bac_yeu_cau_ngoai_ngu': 3, 'han_nn': '2030-11-01'},
    {'id': 2, 'ma_sv': '2121050002', 'ho_ten': 'B', 'lop': 'L1', 'khoa_hoc': 'K66', 'ten_khoa': 'CNTT', 'ten_nganh': 'KTPM',
     'email_truong': 'b@x', 'dat_nn': False, 'dat_th': True, 'dat_chuan_dau_ra': False, 'nhom': 'CHUA_DAT', 'nguy_co': True,
     'muc_do': 'HIGH', 'ly_do_nguy_co': ['Năm cuối chưa đạt chuẩn đầu ra'], 'nam_thu': 6, 'nam_cuoi': True,
     'trang_thai_nn': 'CHUA_DAT', 'trang_thai_th': 'DAT', 'trang_thai_nn_label': 'Chưa đạt', 'trang_thai_th_label': 'Đạt',
     'bac_yeu_cau_ngoai_ngu': 3},
]
THONG_KE = {'tong': {'nhom': 'Toàn bộ', 'tong': 2, 'dat_nn': 1, 'dat_th': 2, 'dat_cdr': 1, 'chua_dat': 1, 'chua_thi': 0,
                     'nguy_co': 1, 'nam_cuoi_chua_dat': 1, 'ti_le_nn': 50.0, 'ti_le_th': 100.0, 'ti_le_cdr': 50.0}}
THONG_KE['nhom'] = [dict(THONG_KE['tong'], nhom='L1')]


def fake_get(url, params=None, headers=None, timeout=None):
    m = mock.Mock(status_code=200)
    m.json.return_value = {'count': 2, 'results': ROWS} if 'bulk-cdr-status' in url else THONG_KE if 'thong-ke' in url else []
    fake_get.last_headers = headers
    return m


class ReportTests(TestCase):
    def setUp(self):
        t = AccessToken()
        t['user_id'], t['role'], t['khoa_id'] = 1, 'khoa', 5
        self.tok = f'Bearer {t}'
        self.c = APIClient()
        self.c.credentials(HTTP_AUTHORIZATION=self.tok)
        p = mock.patch('reports.views.requests.get', side_effect=fake_get)
        p.start()
        self.addCleanup(p.stop)

    def test_dashboard_va_chuyen_tiep_token(self):
        r = self.c.get('/api/dashboard/').json()
        self.assertEqual((r['tong_sinh_vien'], r['dat_chuan_dau_ra'], r['so_luong_canh_bao']), (2, 1, 1))
        self.assertEqual(fake_get.last_headers['Authorization'], self.tok)   # giữ phạm vi của cán bộ khoa

    def test_chua_dat_va_xuat_excel(self):
        r = self.c.get('/api/chua-dat-chuan/').json()
        self.assertEqual([x['ma_sv'] for x in r['results']], ['2121050002'])
        x = self.c.get('/api/export-chua-dat-chuan/')
        wb = openpyxl.load_workbook(io.BytesIO(x.content))
        ws = wb.active
        self.assertEqual(ws['B2'].value, '2121050002')
        self.assertIn('Nội dung cần chăm sóc', [c.value for c in ws[1]])

    def test_xet_tot_nghiep(self):
        r = self.c.get('/api/xet-tot-nghiep/?khoa_hoc=K66').json()
        self.assertEqual((r['tong'], r['du_dieu_kien'], r['chua_du_dieu_kien']), (2, 1, 1))
        x = self.c.get('/api/xet-tot-nghiep/?khoa_hoc=K66&export=1')
        self.assertEqual(openpyxl.load_workbook(io.BytesIO(x.content)).sheetnames, ['Du dieu kien CDR', 'Chua du dieu kien'])

    def test_thong_ke_theo_nhom_va_excel(self):
        r = self.c.get('/api/thong-ke-theo-nhom/?nhom_theo=lop').json()
        self.assertEqual(r['nhom'][0]['ten'], 'L1')
        x = self.c.get('/api/export-thong-ke/')
        self.assertEqual(len(openpyxl.load_workbook(io.BytesIO(x.content)).sheetnames), 4)

    def test_sinh_vien_khong_truy_cap(self):
        t = AccessToken()
        t['user_id'], t['role'] = 9, 'student'
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {t}')
        self.assertEqual(c.get('/api/dashboard/').status_code, 403)
