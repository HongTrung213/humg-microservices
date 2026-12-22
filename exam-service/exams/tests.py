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


# ---------------------------------------------------------------- TATC (kết quả học Tiếng Anh tăng cường)
def _file_tatc(rows, lap_tieu_de=True):
    """File giống mẫu "KQ học TATC đợt ..." của Trung tâm: 3 dòng tiêu đề, cột tên không tiêu đề,
    "Chuyên\\ncần", cột Check HP, dòng tiêu đề lặp lại giữa bảng."""
    from io import BytesIO
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = 'TH KQ LỚP HỌC'
    ws.append(['TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT'])
    ws.append(['TRUNG TÂM NGOẠI NGỮ - TIN HỌC HUMG'])
    ws.append(['DANH SÁCH KẾT QUẢ HỌC TATC ĐỢT 4 NĂM 2026'])
    hdr = ['STT', 'Mã SV', 'Họ và Tên', None, 'Khóa', 'Chuyên\ncần', 'Kết quả kiểm tra', 'Nhóm', 'Ghi chú', 'GV', 'Check HP']
    ws.append(hdr)
    for i, r in enumerate(rows, 1):
        ws.append([i] + list(r) + [1635300])
        if lap_tieu_de and i == 2:
            ws.append(hdr)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    buf.name = 'KQ_hoc_TATC.xlsx'
    return buf


DU, KHONG = 'Đủ điều kiện học tiếng Anh chính khóa', 'Không đủ điều kiện học tiếng Anh chính khóa'
ROWS_TATC = [
    ('2621040242', 'Phạm Dương', 'Huy', 'K71', 'Đạt', 77.75, '2026.04.15', DU, 'Vũ Thu Hường'),
    ('2621040086', 'Ngô Quỳnh', 'Anh', 'K71', 'Đạt', 45.25, '2026.04.15', KHONG, 'Vũ Thu Hường'),
    ('2521060516', 'Đoàn Vũ', 'Duy', 'K70', 'Không Đạt', 61.75, '2026.04.16', KHONG, 'Lê Vân Hương'),
    ('2421010117', 'Dương Đình', 'Tâm', 'K69', 'không Đạt', 85, '2026.04.25', DU, 'Đặng Thanh Mai'),   # file ghi sai
]


class TatcTests(TestCase):
    def setUp(self):
        self.c = APIClient()
        self.c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        self.dot = DotThi.objects.create(ma_dot='TATC-4-2026', ten_dot='Kết quả học TATC đợt 4/2026', loai='TATC',
                                         ngay_bat_dau=date(2026, 4, 15), ngay_ket_thuc=date(2026, 4, 25))
        self.map = {r[0]: i + 1 for i, r in enumerate(ROWS_TATC)}

    def test_quy_tac_chuyen_can_va_diem(self):
        self.assertTrue(tinh_ket_qua_dat('TATC', 77.75, chuyen_can='Đạt'))
        self.assertTrue(tinh_ket_qua_dat('TATC', 50, chuyen_can='Đạt'))
        self.assertFalse(tinh_ket_qua_dat('TATC', 47.5, chuyen_can='Đạt'))
        for cc in ('Không đạt', 'Không Đạt', 'không Đạt'):
            self.assertFalse(tinh_ket_qua_dat('TATC', 90, chuyen_can=cc))
        self.assertTrue(tinh_ket_qua_dat('TATC', 60, chuyen_can=''))       # file không có cột chuyên cần
        self.assertTrue(tinh_ket_qua_dat('CDR_TIN_HOC', 60, chuyen_can='Không đạt'))   # môn khác không xét chuyên cần
        self.assertEqual(self.dot.mon_thi, 'TATC')

    def _post(self, dry_run):
        data = {'dot_thi_id': self.dot.id, 'loai': 'tatc', 'file': _file_tatc(ROWS_TATC)}
        if dry_run:
            data['dry_run'] = '1'
        with mock.patch('exams.views._build_mssv_map', return_value=dict(self.map)):
            return self.c.post('/api/import-exam-scores/', data, format='multipart')

    def test_xem_truoc_bao_dong_lech(self):
        r = self._post(dry_run=True)
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual(j['tong_dong'], 4)                  # dòng tiêu đề lặp lại bị bỏ qua
        self.assertEqual(j['dat'], 1)
        self.assertEqual(len(j['lech']), 1)
        self.assertIn('2421010117', j['lech'][0])
        s0 = j['sample'][0]
        self.assertEqual((s0['ho_ten'], s0['chuyen_can'], s0['nhom'], s0['giang_vien']),
                         ('Phạm Dương Huy', 'Đạt', '2026.04.15', 'Vũ Thu Hường'))
        self.assertEqual(LichSuThi.objects.count(), 0)

    def test_nhap_luu_ket_qua(self):
        r = self._post(dry_run=False)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['created'], 4)
        ls = {l.sinh_vien_id: l for l in LichSuThi.objects.filter(dot_thi=self.dot)}
        huy = ls[self.map['2621040242']]
        self.assertTrue(huy.ket_qua_dat)
        self.assertEqual((huy.mon_thi, huy.chuyen_can, huy.nhom, huy.giang_vien, huy.xep_loai),
                         ('TATC', 'Đạt', '2026.04.15', 'Vũ Thu Hường', DU))
        self.assertFalse(ls[self.map['2621040086']].ket_qua_dat)
        self.assertFalse(ls[self.map['2521060516']].ket_qua_dat)
        tam = ls[self.map['2421010117']]
        self.assertFalse(tam.ket_qua_dat)                      # chuyên cần không đạt -> không đủ, dù file ghi "Đủ"
        self.assertEqual(tam.xep_loai, KHONG)
        self.assertIn('File ghi', tam.ghi_chu)
        # Nhập lại cùng file: cập nhật, không tạo trùng
        r = self._post(dry_run=False)
        self.assertEqual((r.json()['created'], r.json()['updated']), (0, 4))
        # Lọc theo môn (nhiều môn) và kết quả
        r = self.c.get('/api/lichsuthi/', {'mon_thi': 'TA_DAU_VAO,TATC', 'ket_qua_dat': 'true'})
        self.assertEqual([x['sinh_vien_id'] for x in r.json()], [self.map['2621040242']])
        # Xuất bảng điểm có sheet TATC
        from io import BytesIO
        from openpyxl import load_workbook
        with mock.patch('exams.views.requests.get', side_effect=Exception('offline')):
            r = self.c.get(f'/api/dotthi/{self.dot.id}/export-scores/')
        wb = load_workbook(BytesIO(r.content))
        ws = wb['Kết quả học TATC']
        self.assertEqual(ws.cell(row=4, column=8).value, 'Chuyên cần')
        self.assertIn('Đủ điều kiện: 1', ws['A2'].value)

    def test_dot_tatc_khong_nhap_lich_thi(self):
        with mock.patch('exams.views._build_mssv_map', return_value={}):
            r = self.c.post('/api/import-exam-schedule/', {'dot_thi_id': self.dot.id, 'file': _file_tatc(ROWS_TATC)}, format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertIn('TATC', r.json()['error'])

    def test_khong_nhap_tatc_vao_dot_mon_khac(self):
        dot = DotThi.objects.create(ma_dot='NN-9', ten_dot='CĐR NN', loai='CDR_NN', ngay_bat_dau=date(2026, 4, 1), ngay_ket_thuc=date(2026, 4, 1))
        r = self.c.post('/api/import-exam-scores/', {'dot_thi_id': dot.id, 'loai': 'tatc', 'file': _file_tatc(ROWS_TATC)}, format='multipart')
        self.assertEqual(r.status_code, 400)
