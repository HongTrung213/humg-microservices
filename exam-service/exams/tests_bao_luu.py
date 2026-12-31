"""Đối chiếu đăng ký thi bảo lưu với điểm từng phần đợt cũ; lọc "Bảo lưu" ở danh sách; cột bảo lưu trong file xuất;
gợi ý kết quả cũ trên form sinh viên."""
from datetime import timedelta
from io import BytesIO

from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from openpyxl import load_workbook

from . import doi_chieu_bao_luu as dc
from .models import DangKyThi as DK, DotThi, LichSuThi
from .tests_dangkythi import SV, api, tao_dot


class TenDotTests(SimpleTestCase):
    def test_doc_so_dot_va_nam_hoc(self):
        self.assertEqual(dc.phan_tich_ten('Đợt II+III năm học 2025-2026'), ([2, 3], '2025-2026'))
        self.assertEqual(dc.phan_tich_ten('Đợt IV, V, VI, VII năm học 2025-2026'), ([4, 5, 6, 7], '2025-2026'))
        self.assertEqual(dc.phan_tich_ten('đợt 2 năm học 2026 - 2027'), ([2], '2026-2027'))
        self.assertEqual(dc.phan_tich_ten('Tháng 9'), ([], ''))


class DoiChieuTests(TestCase):
    def setUp(self):
        self.cb, self.gw = api('staff'), api('service')
        hom_nay = timezone.localdate()
        self.dot = tao_dot(le_phi_bao_luu=150000, nguong_bao_luu_1=25, nguong_bao_luu_2=25,
                           cac_dot_bao_luu='Đợt II năm học 2026-2027\nĐợt I năm học 2024-2025\nĐợt I năm học 2025-2026')
        self.cu = DotThi.objects.create(ma_dot='TH-II-2627', ten_dot='Đợt II năm học 2026-2027 – Chuẩn đầu ra CNTT',
                                        loai='CDR_TH', so_dot=2, nam_hoc='2026-2027',
                                        ngay_bat_dau=hom_nay - timedelta(days=45), ngay_ket_thuc=hom_nay - timedelta(days=44))
        DotThi.objects.create(ma_dot='TH-I-2425', ten_dot='Đợt I năm học 2024-2025 – Chuẩn đầu ra CNTT', loai='CDR_TH',
                              ngay_bat_dau=hom_nay - timedelta(days=800), ngay_ket_thuc=hom_nay - timedelta(days=799))
        diem = {31: (30, 12), 32: (20, 10), 33: (0, 0), 34: (30, 30)}
        for sv, (tn, th) in diem.items():
            LichSuThi.objects.create(sinh_vien_id=sv, dot_thi=self.cu, mon_thi='CDR_TIN_HOC', diem_thanh_phan_1=tn,
                                     diem_thanh_phan_2=th, diem_tong=tn + th,
                                     ghi_chu='Vắng thi' if sv == 33 else None)

    def _dk(self, ma, sv_id, phan, dot_bl='Đợt II năm học 2026-2027'):
        r = self.cb.post(f'/api/dangkythi/dot/{self.dot.id}/them/', dict(
            SV, ma_sv=ma, sinh_vien_id=sv_id, hinh_thuc='BAO_LUU', phan_bao_luu=phan, dot_bao_luu=dot_bl), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        return DK.objects.get(ma_sv=ma)

    def test_cac_truong_hop(self):
        ca = [self._dk('2591050001', 31, 'TN'), self._dk('2591050002', 31, 'TH'), self._dk('2591050003', 33, 'TN'),
              self._dk('2591050004', 34, 'TN'), self._dk('2591050005', 35, 'TN'),
              self._dk('2591050006', 31, 'TN', 'Đợt I năm học 2024-2025'),
              self._dk('2591050007', 31, 'TN', 'Đợt I năm học 2025-2026')]
        kq = dc.doi_chieu_nhieu(DK.objects.filter(id__in=[d.id for d in ca]).select_related('dot'))
        self.assertEqual([kq[d.id]['ma'] for d in ca],
                         ['HOP_LE', 'DUOI_NGUONG', 'VANG', 'DA_DAT', 'CHUA_CO_DIEM', 'QUA_HAN', 'CHUA_CO_DIEM'])
        self.assertEqual(kq[ca[0].id]['chi_tiet'], 'Đợt II năm học 2026-2027: Trắc nghiệm 30 (tối thiểu 25).')
        self.assertIn('Không có điểm của sinh viên', kq[ca[4].id]['chi_tiet'])
        self.assertIn('chưa có trong phần mềm', kq[ca[6].id]['chi_tiet'])
        self.dot.nguong_bao_luu_1 = None
        self.dot.save()
        x = dc.doi_chieu_nhieu(DK.objects.filter(id=ca[0].id).select_related('dot'))[ca[0].id]
        self.assertEqual(x['ma'], 'CO_DIEM')
        self.assertTrue(x['can_kiem_tra'])                               # chưa đặt điểm tối thiểu: cán bộ xem

    def test_loc_tong_va_file_xuat(self):
        self._dk('2591050001', 31, 'TN')
        self._dk('2591050002', 32, 'TN')
        r = self.cb.post(f'/api/dangkythi/dot/{self.dot.id}/them/', dict(SV, ma_sv='2591050009'), format='json')
        self.assertEqual(r.status_code, 201)
        url = f'/api/dangkythi/dot/{self.dot.id}/'
        d = self.cb.get(url).json()
        self.assertEqual(d['bao_luu'], {'tong': 2, 'can_kiem_tra': 1})
        self.assertEqual(len(self.cb.get(url, {'hinh_thuc': 'BAO_LUU'}).json()['rows']), 2)
        self.assertEqual(len(self.cb.get(url, {'hinh_thuc': 'TOAN_PHAN'}).json()['rows']), 1)
        kt = self.cb.get(url, {'hinh_thuc': 'CAN_KIEM_TRA'}).json()['rows']
        self.assertEqual([(x['ma_sv'], x['doi_chieu']['ma']) for x in kt], [('2591050002', 'DUOI_NGUONG')])
        ws = load_workbook(BytesIO(self.cb.get(f'/api/dangkythi/dot/{self.dot.id}/xuat-doi-soat/').content)).active
        hdr = [c.value for c in ws[1]]
        self.assertEqual(hdr[15], 'Đã đối soát')
        i = hdr.index('Đối chiếu bảo lưu')
        self.assertEqual(hdr[i - 2:i], ['Phần bảo lưu', 'Đợt bảo lưu'])
        dong = {r[2]: r for r in ws.iter_rows(min_row=2, values_only=True)}
        self.assertEqual(dong['2591050001'][i - 2:i + 1], ('Phần 1: Trắc nghiệm', 'Đợt II năm học 2026-2027',
                                                           'Hợp lệ: Đợt II năm học 2026-2027: Trắc nghiệm 30 (tối thiểu 25).'))
        self.assertEqual(dong['2591050009'][i], None)

    def test_cau_hinh_nguong_va_goi_y_sinh_vien(self):
        r = self.cb.patch(f'/api/dangkythi/dot/{self.dot.id}/cau-hinh/', {'nguong_bao_luu_1': '22,5',
                                                                         'nguong_bao_luu_2': ''}, format='json')
        self.assertEqual((r.json()['nguong_bao_luu_1'], r.json()['nguong_bao_luu_2']), (22.5, None))
        self.assertEqual(self.cb.patch(f'/api/dangkythi/dot/{self.dot.id}/cau-hinh/', {'nguong_bao_luu_1': 'x'},
                                       format='json').status_code, 400)
        d = self.gw.get('/api/dangkythi/sv/2591050001/', {'sinh_vien_id': 32}).json()['dot_mo'][0]
        self.assertEqual(d['ket_qua_cu'], [{'ten_dot': 'Đợt II năm học 2026-2027', 'tong': '30', 'dat': False,
                                            'vang': False, 'ngay_thi': self.cu.ngay_bat_dau.strftime('%d/%m/%Y'),
                                            'phan': [{'ten': 'Phần 1: Trắc nghiệm', 'diem': '20'},
                                                     {'ten': 'Phần 2: Thực hành', 'diem': '10'}]}])
        self._dk('2591050001', 31, 'TN')
        reg = self.gw.get('/api/dangkythi/sv/2591050001/').json()['dang_ky'][0]
        self.assertNotIn('doi_chieu', reg)                                # sinh viên không thấy kết quả đối chiếu
