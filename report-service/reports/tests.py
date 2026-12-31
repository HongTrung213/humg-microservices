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
     'trang_thai_nn_label': 'Đạt', 'trang_thai_th_label': 'Đạt', 'bac_yeu_cau_ngoai_ngu': 3, 'han_nn': '2030-11-01',
     'nhom_nn': 'DAT', 'nhom_th': 'DAT', 'nguy_co_nn': False, 'nguy_co_th': False, 'muc_do_nn': '', 'muc_do_th': '',
     'ly_do_nn': [], 'ly_do_th': [], 'dat_dot': True},
    {'id': 2, 'ma_sv': '2121050002', 'ho_ten': 'B', 'lop': 'L1', 'khoa_hoc': 'K66', 'ten_khoa': 'CNTT', 'ten_nganh': 'KTPM',
     'email_truong': 'b@x', 'dat_nn': False, 'dat_th': True, 'dat_chuan_dau_ra': False, 'nhom': 'CHUA_DAT', 'nguy_co': True,
     'muc_do': 'HIGH', 'ly_do_nguy_co': ['Năm cuối chưa đạt chuẩn đầu ra'], 'nam_thu': 6, 'nam_cuoi': True,
     'trang_thai_nn': 'CHUA_DAT', 'trang_thai_th': 'DAT', 'trang_thai_nn_label': 'Chưa đạt', 'trang_thai_th_label': 'Đạt',
     'bac_yeu_cau_ngoai_ngu': 3, 'nhom_nn': 'CHUA_DAT', 'nhom_th': 'DAT', 'nguy_co_nn': True, 'nguy_co_th': False,
     'muc_do_nn': 'HIGH', 'muc_do_th': '', 'ly_do_nn': ['Năm cuối chưa đạt CĐR ngoại ngữ'], 'ly_do_th': [], 'dat_dot': False},
]
THONG_KE = {'tong': {'nhom': 'Toàn bộ', 'tong': 2, 'dat_nn': 1, 'dat_th': 2, 'dat_cdr': 1, 'chua_dat': 1, 'chua_thi': 0,
                     'nguy_co': 1, 'nam_cuoi_chua_dat': 1, 'ti_le_nn': 50.0, 'ti_le_th': 100.0, 'ti_le_cdr': 50.0}}
THONG_KE['nhom'] = [dict(THONG_KE['tong'], nhom='L1')]


DOT = {'id': 7, 'ten': 'Giao ĐA/KL HK2', 'mon': 'NN', 'ten_mon': 'CĐR Ngoại ngữ', 'ten_loai_moc': 'Xét nhận đồ án / khóa luận', 'ngay_xet': '2026-11-30',
       'khoa_hoc': 'K69', 'ten_trang_thai': 'Đã chốt', 'nguoi_chot': 'phongdt', 'chot_luc': '2026-12-01T09:30:00'}


def fake_get(url, params=None, headers=None, timeout=None):
    m = mock.Mock(status_code=200)
    if 'dot-xet' in url:
        m.json.return_value = {'dot': DOT, 'nguon': 'chot', 'results': ROWS}
    else:
        m.json.return_value = {'count': 2, 'results': ROWS} if 'bulk-cdr-status' in url else THONG_KE if 'thong-ke' in url else []
    fake_get.last_headers = headers
    fake_get.last_url, fake_get.last_params = url, params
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
        self.assertEqual((r['tong_sinh_vien'], r['dat_ngoai_ngu'], r['dat_tin_hoc'], r['ti_le_nn'], r['ti_le_th']),
                         (2, 1, 2, 50.0, 100.0))
        self.assertEqual((r['so_luong_canh_bao_nn'], r['so_luong_canh_bao_th'], r['nhom_nn']['CHUA_DAT']), (1, 0, 1))
        self.assertNotIn('dat_chuan_dau_ra', r)                              # không còn chỉ số "đạt cả hai"
        self.assertEqual(fake_get.last_headers['Authorization'], self.tok)   # giữ phạm vi của cán bộ khoa

    def test_chua_dat_va_xuat_excel(self):
        r = self.c.get('/api/chua-dat-chuan/?loai=nn').json()
        self.assertEqual(([x['ma_sv'] for x in r['results']], r['ten_mon']), (['2121050002'], 'CĐR Ngoại ngữ'))
        self.assertEqual(self.c.get('/api/chua-dat-chuan/?loai=th').json()['count'], 0)
        x = self.c.get('/api/export-chua-dat-chuan/')
        wb = openpyxl.load_workbook(io.BytesIO(x.content))
        self.assertEqual(wb.sheetnames, ['Chua dat CDR NN', 'Chua dat CDR Tin hoc'])
        ws = wb['Chua dat CDR NN']
        self.assertEqual(ws['B2'].value, '2121050002')
        head = [c.value for c in ws[1]]
        self.assertIn('Nội dung cần chăm sóc', head)
        self.assertNotIn('Đạt CĐR', head)
        self.assertEqual(ws.cell(2, head.index('Nội dung cần chăm sóc') + 1).value, 'Năm cuối chưa đạt CĐR ngoại ngữ')

    def test_xet_tot_nghiep(self):
        r = self.c.get('/api/xet-tot-nghiep/?khoa_hoc=K66').json()
        self.assertEqual((r['tong'], r['du_dieu_kien'], r['chua_du_dieu_kien']), (2, 1, 1))
        x = self.c.get('/api/xet-tot-nghiep/?khoa_hoc=K66&export=1&moc=TOT_NGHIEP&ngay_xet=2026-12-31')
        self.assertEqual((fake_get.last_params['moc'], fake_get.last_params['ngay_xet']), ('TOT_NGHIEP', '2026-12-31'))
        wb = openpyxl.load_workbook(io.BytesIO(x.content))
        self.assertEqual(wb.sheetnames, ['Dat', 'Chua dat'])
        header = [c.value for c in wb['Dat'][1]]
        self.assertNotIn('CNTT', header)                                     # danh sách CĐR NN: chỉ cột ngoại ngữ
        for col in ('Chương trình', 'Quy định áp dụng', 'Hình thức đạt NN', 'Số, ngày QĐ công nhận NN', 'Bảo lưu NN',
                    'Trạng thái hồ sơ', 'Mốc xét', 'Ngày xét'):
            self.assertIn(col, header)

    def test_xuat_dot_xet(self):
        x = self.c.get('/api/xet-cdr/dot/7/')
        self.assertTrue(fake_get.last_url.endswith('cdr/dot-xet/7/ket-qua/'))
        wb = openpyxl.load_workbook(io.BytesIO(x.content))
        self.assertEqual(wb.sheetnames, ['Thong tin dot', 'Dat', 'Chua dat'])
        info = {r[0].value: r[1].value for r in wb['Thong tin dot'].iter_rows(min_row=2)}
        self.assertEqual((info['Tên đợt'], info['Chuẩn xét'], info['Đạt CĐR Ngoại ngữ']), ('Giao ĐA/KL HK2', 'CĐR Ngoại ngữ', 1))
        self.assertIn('Bản chụp', info['Dữ liệu'])
        self.assertEqual(wb['Dat']['B2'].value, '2121050001')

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
