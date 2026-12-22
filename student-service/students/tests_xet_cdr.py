"""
Kiểm thử Đợt 1 theo trả lời khảo sát nghiệp vụ lần 1:
- A1/E1: xét theo mốc (CLC bậc 3 khi nhận ĐA/KL, bậc 4 khi tốt nghiệp), giữ kết quả đã công nhận tại mốc.
- A2: CT tiên tiến chỉ nhận chứng chỉ trong danh sách tương đương, không tính kỳ kiểm tra của Trung tâm.
- E2/E3: danh sách CĐR Trung tâm lập, chốt gửi Phòng ĐT (bản chụp), mở khóa có lý do + người duyệt.
  Phòng ĐT quyết định giao ĐA/KL / tốt nghiệp – chỉ xem danh sách đã gửi (trao đổi 08/12/2026).
"""
from datetime import date
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from . import cdr_engine
from .cdr_engine import evaluate
from .models import CauHinhCanhBao, DotXetCDR, KetQuaXetCDR, Khoa, LichSuDotXet, NganhDaoTao, SinhVien, TieuChiCDR
from .tests import DANH_MUC, DOTS, TODAY, shared, sv, thi, token

TC_CLC = {'id': 2, 'ten': 'CLC', 'chuong_trinh': 'CLC', 'loai_nganh': '', 'nganh_id': None, 'khoa_tu': None,
          'khoa_den': None, 'bac_ngoai_ngu': 4, 'bac_ngoai_ngu_moc_dakl': 3, 'yeu_cau_tin_hoc': True, 'hieu_luc_thang': 60}
TC_TT = {'id': 3, 'ten': 'Tiên tiến', 'chuong_trinh': 'TIEN_TIEN', 'loai_nganh': '', 'nganh_id': None, 'khoa_tu': None,
         'khoa_den': None, 'bac_ngoai_ngu': 4, 'yeu_cau_tin_hoc': True, 'hieu_luc_thang': 60,
         'tinh_ky_thi_trung_tam': False, 'chi_chung_chi_tien_tien': True,
         'nguong_chung_chi': {'IELTS': 5.5, 'TOEIC': 660, 'TOEFL_ITP': 550, 'TOEFL_IBT': 65}}
DM = dict(DANH_MUC)
DM.update({
    30: {'id': 30, 'ten_danh_muc': 'LanguageCert Academic 60–74', 'loai': 'NGOAI_NGU', 'bac': 4,
         'nhom': 'LANGUAGECERT_ACADEMIC', 'ngon_ngu': 'Anh', 'dung_cho_tien_tien': True},
    31: {'id': 31, 'ten_danh_muc': 'LanguageCert ESOL B2', 'loai': 'NGOAI_NGU', 'bac': 4, 'nhom': 'LANGUAGECERT',
         'ngon_ngu': 'Anh'},
    32: {'id': 32, 'ten_danh_muc': 'VEPT từ 43', 'loai': 'NGOAI_NGU', 'bac': 3, 'nhom': 'VEPT', 'ngon_ngu': 'Anh',
         'dung_cho_tien_tien': True},
})
DOTS_QD = dict(DOTS)
DOTS_QD[1] = dict(DOTS[1], so_qd_cong_nhan='1234/QĐ-MĐC')


def sh(tc=None):
    s = shared(tc)
    s['danh_muc'] = DM
    s['dots'] = DOTS_QD
    return s


def cc(dm, ngay='2026-06-01', diem=None, **kw):
    d = {'danh_muc': DM[dm], 'trang_thai': 'DAT', 'ngay_cap': ngay, 'ngay_het_han': None, 'hinh_thuc_thi': '', 'diem_so': diem}
    d.update(kw)
    return d


class MocXetTests(TestCase):
    def test_clc_bac_3_khi_nhan_dakl_bac_4_khi_tot_nghiep(self):
        clc = sv(chuong_trinh='CLC', khoa_hoc='K69', nam_nhap_hoc=2024)
        bac3 = [thi('CDR_NGOAI_NGU', 1, 92, True)]
        r = evaluate(clc, bac3, [], sh([TC_CLC]), TODAY, moc='DA_KL')
        self.assertEqual((r['moc'], r['bac_yeu_cau_ngoai_ngu'], r['bac_tot_nghiep'], r['dat_nn']), ('DA_KL', 3, 4, True))
        r = evaluate(clc, bac3, [], sh([TC_CLC]), TODAY, moc='TOT_NGHIEP')
        self.assertEqual((r['bac_yeu_cau_ngoai_ngu'], r['dat_nn']), (4, False))
        bac4 = [thi('CDR_NGOAI_NGU', 1, 95, True, 'Đạt bậc 4')]
        self.assertTrue(evaluate(clc, bac4, [], sh([TC_CLC]), TODAY, moc='TOT_NGHIEP')['dat_nn'])

    def test_k68_chi_co_moc_tot_nghiep(self):
        clc = sv(chuong_trinh='CLC', khoa_hoc='K68', nam_nhap_hoc=2023)
        r = evaluate(clc, [thi('CDR_NGOAI_NGU', 1, 92, True)], [], sh([TC_CLC]), TODAY, moc='DA_KL')
        self.assertEqual((r['moc'], r['bac_yeu_cau_ngoai_ngu'], r['dat_nn']), ('TOT_NGHIEP', 4, False))
        self.assertIn('QĐ 1164', r['quy_dinh_ap_dung'])

    def test_moc_mac_dinh_la_moc_ke_tiep(self):
        k69 = sv(khoa_hoc='K69', nam_nhap_hoc=2024)
        self.assertEqual(evaluate(k69, [], [], sh(), TODAY)['moc'], 'DA_KL')
        giu = {'ten_dot': 'Giao ĐA/KL HK2', 'ngay_chot': '2026-01-10', 'dat_nn': True, 'dat_th': True,
               'nguon_nn': 'Kỳ kiểm tra X', 'nguon_th': 'Kỳ kiểm tra Y', 'bac_yeu_cau_ngoai_ngu': 3}
        r = evaluate(k69, [], [], sh(), TODAY, ket_qua_moc=giu)
        self.assertEqual(r['moc'], 'TOT_NGHIEP')
        self.assertEqual(r['moc_cdr'], 'Trước khi công nhận tốt nghiệp')

    def test_giu_ket_qua_tai_moc_du_qua_60_thang(self):
        k69 = sv(khoa_hoc='K69', nam_nhap_hoc=2024)
        cu = [thi('CDR_NGOAI_NGU', 2, 95, True), thi('CDR_TIN_HOC', 2, 70, True)]    # đợt 2020 -> hết hạn
        self.assertEqual(evaluate(k69, cu, [], sh(), TODAY, moc='TOT_NGHIEP')['trang_thai_nn'], 'HET_HAN')
        giu = {'ten_dot': 'Giao ĐA/KL HK2', 'ngay_chot': '2026-01-10', 'dat_nn': True, 'dat_th': True,
               'nguon_nn': 'Kỳ kiểm tra CĐR NN 2020', 'nguon_th': 'Kỳ kiểm tra CĐR CNTT 2020', 'bac_yeu_cau_ngoai_ngu': 3}
        r = evaluate(k69, cu, [], sh(), TODAY, moc='TOT_NGHIEP', ket_qua_moc=giu)
        self.assertTrue(r['dat_chuan_dau_ra'])
        self.assertTrue(r['giu_ket_qua_moc_nn'] and r['giu_ket_qua_moc_th'])
        self.assertEqual(r['hinh_thuc_nn'], 'Giữ kết quả tại mốc ĐA/KL')
        self.assertIsNone(r['han_nn'])
        self.assertIn('chốt 10/01/2026', r['nguon_nn'])
        self.assertFalse(r['nguy_co'])

    def test_clc_khong_giu_nn_vi_tot_nghiep_can_bac_4(self):
        clc = sv(chuong_trinh='CLC', khoa_hoc='K69', nam_nhap_hoc=2024)
        giu = {'ten_dot': 'Giao ĐA/KL', 'ngay_chot': '2026-01-10', 'dat_nn': True, 'dat_th': True,
               'nguon_nn': 'x', 'nguon_th': 'y', 'bac_yeu_cau_ngoai_ngu': 3}
        r = evaluate(clc, [], [], sh([TC_CLC]), TODAY, moc='TOT_NGHIEP', ket_qua_moc=giu)
        self.assertFalse(r['dat_nn'])
        self.assertTrue(r['dat_th'])

    def test_ngay_xet_quyet_dinh_hieu_luc(self):
        e = [thi('CDR_NGOAI_NGU', 1, 92, True)]                                     # QĐ 01/11/2025 -> hạn 01/11/2030
        self.assertTrue(evaluate(sv(), e, [], sh(), date(2030, 10, 31))['dat_nn'])
        self.assertEqual(evaluate(sv(), e, [], sh(), date(2030, 11, 2))['trang_thai_nn'], 'HET_HAN')

    def test_cot_moi_hinh_thuc_qd_bao_luu_ho_so(self):
        bao_luu = [{'loai': 'NN', 'trang_thai': 'ACTIVE', 'danh_sach_phan': 'Nghe, Đọc', 'ngay_het_han': '2027-06-01'},
                   {'loai': 'TH', 'trang_thai': 'ACTIVE', 'danh_sach_phan': 'Trắc nghiệm', 'ngay_het_han': '2025-01-01'}]
        cho = {'danh_muc': 12, 'trang_thai': 'CHO', 'ngay_cap': '2026-01-01'}
        r = evaluate(sv(), [thi('CDR_NGOAI_NGU', 1, 92, True)], [cho], sh(), TODAY, bao_luu=bao_luu)
        self.assertEqual(r['hinh_thuc_nn'], 'Kỳ kiểm tra của Trung tâm')
        self.assertEqual(r['qd_nn'], '1234/QĐ-MĐC, 01/11/2025')
        self.assertEqual(r['bao_luu_nn'], 'Nghe, Đọc (đến 01/06/2027)')
        self.assertEqual(r['bao_luu_th'], '')                                         # đã hết hạn bảo lưu
        self.assertEqual(r['ho_so_cho'], 'Chứng chỉ CNTT chờ xác thực')
        r = evaluate(sv(mien_ngoai_ngu=True, ly_do_mien='Bằng ĐH NNA', so_qd_mien='99/QĐ'), [], [], sh(), TODAY)
        self.assertEqual((r['hinh_thuc_nn'], r['qd_nn']), ('Miễn', '99/QĐ'))


class TienTienTests(TestCase):
    tt = sv(chuong_trinh='TIEN_TIEN')

    def test_khong_tinh_ky_kiem_tra_trung_tam(self):
        r = evaluate(self.tt, [thi('CDR_NGOAI_NGU', 1, 99, True, 'Đạt bậc 4')], [], sh([TC_TT]), TODAY)
        self.assertFalse(r['dat_nn'])
        self.assertEqual(r['so_lan_thi_nn'], 0)
        r = evaluate(self.tt, [thi('CDR_TIN_HOC', 4, 70, True)], [], sh([TC_TT]), TODAY)
        self.assertTrue(r['dat_th'])                                                  # CNTT vẫn tính kỳ kiểm tra

    def test_chi_chung_chi_trong_danh_sach(self):
        self.assertTrue(evaluate(self.tt, [], [cc(30)], sh([TC_TT]), TODAY)['dat_nn'])     # LanguageCert Academic
        self.assertFalse(evaluate(self.tt, [], [cc(31)], sh([TC_TT]), TODAY)['dat_nn'])    # ESOL – ngoài danh sách
        self.assertFalse(evaluate(self.tt, [], [cc(32)], sh([TC_TT]), TODAY)['dat_nn'])    # VEPT tối đa bậc 3
        self.assertTrue(evaluate(sv(), [], [cc(31)], sh([TC_TT]), TODAY)['dat_nn'])        # đại trà vẫn nhận


class _ApiBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.k1 = Khoa.objects.create(ma_khoa='CNTT', ten_khoa='Khoa CNTT')
        cls.k2 = Khoa.objects.create(ma_khoa='DC', ten_khoa='Khoa Địa chất')
        cls.ng = NganhDaoTao.objects.create(ten_nganh='Kỹ thuật phần mềm', khoa=cls.k1)
        mk = dict(nam_nhap_hoc=2024, nganh=cls.ng)
        cls.a = SinhVien.objects.create(ma_sv='2421050001', ho_ten='Nguyễn An', khoa=cls.k1, khoa_hoc='K69', lop='DCCTKT69A', **mk)
        cls.b = SinhVien.objects.create(ma_sv='2421050002', ho_ten='Trần Bình', khoa=cls.k2, khoa_hoc='K69', lop='DCDC69', **mk)
        cls.c = SinhVien.objects.create(ma_sv='2121050003', ho_ten='Lê Cường', khoa=cls.k1, khoa_hoc='K66', lop='DCCTKT66',
                                        nam_nhap_hoc=2021, nganh=cls.ng)
        CauHinhCanhBao.get()

    def setUp(self):
        self.exams = {self.a.id: [thi('CDR_NGOAI_NGU', 1, 92, True), thi('CDR_TIN_HOC', 4, 70, True)]}
        p1 = mock.patch.object(cdr_engine, 'load_records', side_effect=lambda *a, **k: (self.exams, {}, {}))
        p2 = mock.patch.object(cdr_engine, 'load_shared', side_effect=lambda *a, **k: dict(
            sh(list(TieuChiCDR.objects.filter(is_active=True).values()))))
        p3 = mock.patch.object(cdr_engine, 'kiem_tra_nguon', side_effect=lambda: list(self.nguon_loi))
        self.nguon_loi = []
        p1.start()
        p2.start()
        p3.start()
        self.addCleanup(mock.patch.stopall)

    def api(self, role, **claims):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=token(role, username=f'{role}_user', **claims))
        return c

    def tao_dot(self, role='staff', **kw):
        data = {'ten': 'Giao ĐA/KL HK2 2026-2027', 'mon': 'NN', 'loai_moc': 'DA_KL', 'ngay_xet': '2026-11-30', 'khoa_hoc': 'k69'}
        data.update(kw)
        return self.api(role).post('/api/cdr/dot-xet/', data, format='json')


class DotXetApiTests(_ApiBase):
    def test_trung_tam_lap_va_chuan_hoa_khoa(self):
        r = self.tao_dot()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['khoa_hoc'], 'K69')
        self.assertEqual(r.json()['lich_su'][0]['hanh_dong'], 'TAO')
        self.assertEqual(self.tao_dot('admin').status_code, 201)
        for role in ('phong_dt', 'khoa', 'teacher', 'ctsv'):
            self.assertEqual(self.tao_dot(role, khoa_id=self.k1.id).status_code, 403, role)

    def test_phong_dt_chi_thay_danh_sach_da_gui(self):
        dot = self.tao_dot().json()
        pdt = self.api('phong_dt')
        self.assertEqual(pdt.get('/api/cdr/dot-xet/').json()['count'], 0)
        r = pdt.get(f"/api/cdr/dot-xet/{dot['id']}/")
        self.assertEqual((r.status_code, r.json()['error']), (404, 'Danh sách này Trung tâm chưa chốt gửi.'))
        self.assertEqual(pdt.get(f"/api/cdr/dot-xet/{dot['id']}/ket-qua/").status_code, 404)
        self.assertEqual(pdt.post(f"/api/cdr/dot-xet/{dot['id']}/chot/").status_code, 403)
        self.assertEqual(self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/").status_code, 200)
        self.assertEqual(pdt.get('/api/cdr/dot-xet/').json()['count'], 1)
        r = pdt.get(f"/api/cdr/dot-xet/{dot['id']}/ket-qua/").json()
        self.assertEqual((r['nguon'], r['tong'], r['du']), ('chot', 2, 1))
        self.assertEqual(pdt.post(f"/api/cdr/dot-xet/{dot['id']}/mo-khoa/", {'ly_do': 'a', 'nguoi_duyet': 'b'}, format='json').status_code, 403)
        self.assertEqual(pdt.delete(f"/api/cdr/dot-xet/{dot['id']}/").status_code, 403)

    def test_ra_soat_truc_tiep_roi_chot_thanh_ban_chup(self):
        dot = self.tao_dot().json()
        r = self.api('staff').get(f"/api/cdr/dot-xet/{dot['id']}/ket-qua/").json()
        self.assertEqual((r['nguon'], r['tong'], r['du']), ('truc_tiep', 2, 1))
        self.assertTrue(all(x['moc'] == 'DA_KL' and x['ngay_xet'] == '2026-11-30' for x in r['results']))

        r = self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()['trang_thai'], r.json()['so_sv'], r.json()['so_dat']), ('DA_CHOT', 2, 1))
        self.assertEqual(KetQuaXetCDR.objects.filter(dot_id=dot['id']).count(), 2)

        self.exams = {}                                                        # dữ liệu thay đổi sau khi chốt
        r = self.api('phong_dt').get(f"/api/cdr/dot-xet/{dot['id']}/ket-qua/?trang_thai=du").json()
        self.assertEqual((r['nguon'], r['du'], r['count']), ('chot', 1, 1))
        self.assertEqual(r['results'][0]['ma_sv'], self.a.ma_sv)

        self.assertEqual(self.api('staff').patch(f"/api/cdr/dot-xet/{dot['id']}/", {'ten': 'X'}, format='json').status_code, 400)
        self.assertEqual(self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/").status_code, 400)

    def test_mo_khoa_can_quyen_ly_do_nguoi_duyet(self):
        dot = self.tao_dot().json()
        self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/")
        url = f"/api/cdr/dot-xet/{dot['id']}/mo-khoa/"
        for role in ('staff', 'phong_dt'):
            self.assertEqual(self.api(role).post(url, {'ly_do': 'a', 'nguoi_duyet': 'b'}, format='json').status_code, 403, role)
        self.assertEqual(self.api('admin').post(url, {'ly_do': 'Sai danh sách'}, format='json').status_code, 400)
        r = self.api('admin').post(url, {'ly_do': 'Bổ sung chứng chỉ', 'nguoi_duyet': 'GĐ Trung tâm'}, format='json')
        self.assertEqual(r.json()['trang_thai'], 'DANG_MO')
        ls = LichSuDotXet.objects.filter(dot_id=dot['id'], hanh_dong='MO_KHOA').get()
        self.assertEqual((ls.ly_do, ls.nguoi_duyet, ls.vai_tro), ('Bổ sung chứng chỉ', 'GĐ Trung tâm', 'admin'))
        self.assertEqual(self.api('phong_dt').get(f"/api/cdr/dot-xet/{dot['id']}/").status_code, 404)  # mở lại -> ẩn
        self.assertEqual(self.api('admin').delete(f"/api/cdr/dot-xet/{dot['id']}/").status_code, 400)  # đã từng chốt

    def test_xoa_dot_chua_chot(self):
        dot = self.tao_dot().json()
        self.assertEqual(self.api('admin').delete(f"/api/cdr/dot-xet/{dot['id']}/").status_code, 204)

    def test_can_bo_khoa_chi_xem_sv_khoa_minh(self):
        dot = self.tao_dot().json()
        self.assertEqual(self.api('khoa', khoa_id=self.k2.id).get(f"/api/cdr/dot-xet/{dot['id']}/ket-qua/").status_code, 404)
        self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/")
        r = self.api('khoa', khoa_id=self.k2.id).get(f"/api/cdr/dot-xet/{dot['id']}/ket-qua/").json()
        self.assertEqual([x['ma_sv'] for x in r['results']], [self.b.ma_sv])

    def test_ket_qua_da_chot_duoc_giu_khi_xet_tot_nghiep(self):
        dot = self.tao_dot().json()
        self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/")
        dot_th = self.tao_dot(mon='TH', ten='Giao ĐA/KL – CĐR Tin học').json()
        self.api('staff').post(f"/api/cdr/dot-xet/{dot_th['id']}/chot/")
        self.exams = {self.a.id: [thi('CDR_NGOAI_NGU', 2, 95, True), thi('CDR_TIN_HOC', 2, 70, True)]}   # nay đã hết hạn
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69').json()
        a = next(x for x in r['results'] if x['ma_sv'] == self.a.ma_sv)
        self.assertEqual(a['moc'], 'TOT_NGHIEP')                         # đã qua mốc ĐA/KL
        self.assertTrue(a['dat_nn'] and a['dat_th'] and a['giu_ket_qua_moc_nn'] and a['giu_ket_qua_moc_th'])
        b = next(x for x in r['results'] if x['ma_sv'] == self.b.ma_sv)
        self.assertEqual(b['moc'], 'DA_KL')                              # chưa đạt tại mốc -> vẫn mốc ĐA/KL
        # mở khóa -> không còn giữ
        self.api('admin').post(f"/api/cdr/dot-xet/{dot['id']}/mo-khoa/", {'ly_do': 'x', 'nguoi_duyet': 'y'}, format='json')
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69&moc=TOT_NGHIEP').json()
        a = next(x for x in r['results'] if x['ma_sv'] == self.a.ma_sv)
        self.assertFalse(a['dat_nn'])                                     # đợt NN mở lại -> không giữ NN
        self.assertTrue(a['dat_th'])                                      # đợt TH vẫn chốt -> vẫn giữ TH

    def test_bulk_status_nhan_moc_va_ngay_xet(self):
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69&moc=TOT_NGHIEP&ngay_xet=2031-01-01').json()
        a = next(x for x in r['results'] if x['ma_sv'] == self.a.ma_sv)
        self.assertEqual((a['moc'], a['ngay_xet'], a['trang_thai_nn']), ('TOT_NGHIEP', '2031-01-01', 'HET_HAN'))


class TieuChiMigrationTests(TestCase):
    def test_du_lieu_mac_dinh_clc_tien_tien(self):
        clc = TieuChiCDR.objects.filter(chuong_trinh='CLC').first()
        tt = TieuChiCDR.objects.filter(chuong_trinh='TIEN_TIEN').first()
        if clc:
            self.assertEqual((clc.bac_ngoai_ngu, clc.bac_ngoai_ngu_moc_dakl), (4, 3))
        if tt:
            self.assertFalse(tt.tinh_ky_thi_trung_tam)
            self.assertTrue(tt.chi_chung_chi_tien_tien)


class NguonDuLieuTests(_ApiBase):
    """Exam / Certificate Service không phản hồi: không chốt được, danh sách / bulk báo thiếu nguồn."""

    def test_khong_chot_khi_mat_nguon(self):
        dot = self.tao_dot().json()
        loi = cdr_engine.NguonDuLieuLoi('Exam Service (kết quả thi, bảo lưu)')
        with mock.patch.object(cdr_engine, 'load_records', side_effect=loi):
            r = self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/")
        self.assertEqual(r.status_code, 503)
        self.assertIn('Exam Service', r.json()['error'])
        self.assertEqual(DotXetCDR.objects.get(pk=dot['id']).trang_thai, 'DANG_MO')
        self.assertFalse(KetQuaXetCDR.objects.filter(dot_id=dot['id']).exists())

    def test_chot_tai_du_lieu_che_do_nghiem_ngat(self):
        dot = self.tao_dot().json()
        self.api('staff').post(f"/api/cdr/dot-xet/{dot['id']}/chot/")
        self.assertTrue(any(c.kwargs.get('strict') for c in cdr_engine.load_records.call_args_list))

    def test_canh_bao_nguon_tren_danh_sach_va_bulk(self):
        self.nguon_loi = ['Certificate Service (chứng chỉ)']
        dot = self.tao_dot().json()
        r = self.api('staff').get(f"/api/cdr/dot-xet/{dot['id']}/ket-qua/").json()
        self.assertEqual(r['canh_bao_nguon'], ['Certificate Service (chứng chỉ)'])
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69').json()
        self.assertEqual(r['canh_bao_nguon'], ['Certificate Service (chứng chỉ)'])


class GetJsonTests(TestCase):
    def test_strict_bao_loi_con_mac_dinh_tra_rong(self):
        import requests
        with mock.patch.object(cdr_engine.requests, 'get', side_effect=requests.ConnectionError):
            self.assertEqual(cdr_engine._get_json(cdr_engine.EXAM_API + 'lichsuthi/'), [])
            with self.assertRaises(cdr_engine.NguonDuLieuLoi):
                cdr_engine._get_json(cdr_engine.EXAM_API + 'lichsuthi/', strict=True)
            self.assertEqual(cdr_engine.kiem_tra_nguon(),
                             ['Exam Service (kết quả thi, bảo lưu)', 'Certificate Service (chứng chỉ)'])


class LamMoiCacheTests(TestCase):
    def test_gateway_xoa_du_lieu_luu_tam_sau_khi_nhap(self):
        cdr_engine._CACHE['records:all'] = (9e18, ['cu'])
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=token('service', username='gateway'))
        self.assertEqual(c.post('/api/cdr/lam-moi/').status_code, 200)
        self.assertEqual(cdr_engine._CACHE, {})

    def test_sinh_vien_khong_duoc_goi(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=token('student', username='2391050001'))
        self.assertIn(c.post('/api/cdr/lam-moi/').status_code, (401, 403))


class TachChuanApiTests(_ApiBase):
    """CĐR Ngoại ngữ và CĐR Tin học xét riêng: đợt rà soát theo môn, lọc và tổng hợp theo môn."""

    def test_tao_dot_phai_chon_mon(self):
        r = self.tao_dot(mon='')
        self.assertEqual(r.status_code, 400)
        self.assertIn('mon', r.json())
        self.assertEqual(self.tao_dot(mon='TH').json()['ten_mon'], 'CĐR Tin học')

    def test_dot_theo_mon_chi_xet_chuan_cua_dot(self):
        self.exams = {self.a.id: [thi('CDR_TIN_HOC', 4, 70, True)], self.b.id: [thi('CDR_NGOAI_NGU', 1, 92, True)]}
        nn = self.tao_dot(mon='NN').json()
        th = self.tao_dot(mon='TH').json()
        r = self.api('staff').get(f"/api/cdr/dot-xet/{nn['id']}/ket-qua/?trang_thai=du").json()
        self.assertEqual(([x['ma_sv'] for x in r['results']], r['du']), ([self.b.ma_sv], 1))
        r = self.api('staff').get(f"/api/cdr/dot-xet/{th['id']}/ket-qua/?trang_thai=du").json()
        self.assertEqual(([x['ma_sv'] for x in r['results']], r['du']), ([self.a.ma_sv], 1))
        r = self.api('staff').post(f"/api/cdr/dot-xet/{th['id']}/chot/").json()
        self.assertEqual((r['so_sv'], r['so_dat']), (2, 1))
        self.assertEqual(self.api('staff').get('/api/cdr/dot-xet/?mon=th').json()['count'], 1)

    def test_chot_dot_nn_chi_giu_ket_qua_nn(self):
        nn = self.tao_dot(mon='NN').json()
        self.api('staff').post(f"/api/cdr/dot-xet/{nn['id']}/chot/")
        self.exams = {}                                                   # sau chốt: dữ liệu thi không còn
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69').json()
        a = next(x for x in r['results'] if x['ma_sv'] == self.a.ma_sv)
        self.assertEqual((a['moc'], a['moc_th']), ('TOT_NGHIEP', 'DA_KL'))
        self.assertTrue(a['giu_ket_qua_moc_nn'] and a['dat_nn'])
        self.assertFalse(a['giu_ket_qua_moc_th'] or a['dat_th'])

    def test_loc_va_tong_hop_theo_mon(self):
        self.exams = {self.a.id: [thi('CDR_NGOAI_NGU', 1, 92, True), thi('CDR_TIN_HOC', 4, 30, False)]}
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69&mon=nn&nhom=DAT').json()
        self.assertEqual([x['ma_sv'] for x in r['results']], [self.a.ma_sv])
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69&mon=th&nhom=CHUA_DAT').json()
        self.assertEqual([x['ma_sv'] for x in r['results']], [self.a.ma_sv])
        r = self.api('admin').get('/api/sinhvien/bulk-cdr-status/?khoa_hoc=K69&mon=th&nhom=CHUA_THI').json()
        self.assertEqual([x['ma_sv'] for x in r['results']], [self.b.ma_sv])
        t = self.api('admin').get('/api/cdr/thong-ke/?khoa_hoc=K69').json()['tong']
        self.assertEqual((t['tong'], t['dat_nn'], t['dat_th'], t['chua_dat_th'], t['chua_thi_th'], t['chua_thi_nn']),
                         (2, 1, 0, 1, 1, 1))
