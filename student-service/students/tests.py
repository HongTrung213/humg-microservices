"""
Kiểm thử Student Service: bộ máy CĐR (quy tắc QĐ 2323) + API phân quyền theo vai trò.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test students
"""
from datetime import date
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from . import cdr_engine
from .cdr_engine import add_months, bac_tu_xep_loai, chon_tieu_chi, evaluate
from .models import CauHinhCanhBao, GhiChuTuVan, Khoa, NganhDaoTao, SinhVien, TieuChiCDR

TODAY = date(2026, 11, 30)
DOTS = {
    1: {'id': 1, 'ten_dot': 'CĐR NN Đợt I 2025-2026', 'ngay_ket_thuc': '2025-10-20', 'ngay_qd_cong_nhan': '2025-11-01', 'thi_thu': False},
    2: {'id': 2, 'ten_dot': 'CĐR NN 2020', 'ngay_ket_thuc': '2020-06-01', 'thi_thu': False},
    3: {'id': 3, 'ten_dot': 'Thi thử NN', 'ngay_ket_thuc': '2026-10-01', 'thi_thu': True},
    4: {'id': 4, 'ten_dot': 'CĐR CNTT Đợt II', 'ngay_ket_thuc': '2026-03-01', 'thi_thu': False},
    5: {'id': 5, 'ten_dot': 'CĐR NN 2022', 'ngay_ket_thuc': '2022-03-01', 'thi_thu': False},
}
DANH_MUC = {
    10: {'id': 10, 'ten_danh_muc': 'IELTS 5.5–6.5', 'loai': 'NGOAI_NGU', 'bac': 4, 'nhom': 'IELTS', 'ngon_ngu': 'Anh'},
    11: {'id': 11, 'ten_danh_muc': 'IELTS 4.0–5.0', 'loai': 'NGOAI_NGU', 'bac': 3, 'nhom': 'IELTS', 'ngon_ngu': 'Anh'},
    12: {'id': 12, 'ten_danh_muc': 'MOS', 'loai': 'TIN_HOC', 'bac': 1, 'nhom': 'MOS'},
    13: {'id': 13, 'ten_danh_muc': 'TOEIC 4 kỹ năng (L&R 600, S&W 270)', 'loai': 'NGOAI_NGU', 'bac': 4, 'nhom': 'TOEIC', 'ngon_ngu': 'Anh'},
    14: {'id': 14, 'ten_danh_muc': 'TOEIC Nghe – Đọc (L&R 450)', 'loai': 'NGOAI_NGU', 'bac': 3, 'nhom': 'TOEIC', 'ngon_ngu': 'Anh', 'khoa_den': 68},
    15: {'id': 15, 'ten_danh_muc': 'LanguageCert B2 Communicator', 'loai': 'NGOAI_NGU', 'bac': 4, 'nhom': 'LANGUAGECERT', 'ngon_ngu': 'Anh', 'cong_nhan_tu': '2026-05-29'},
    16: {'id': 16, 'ten_danh_muc': 'HSK cấp 5', 'loai': 'NGOAI_NGU', 'bac': 5, 'nhom': 'HSK', 'ngon_ngu': 'Trung'},
    17: {'id': 17, 'ten_danh_muc': 'Bằng cử nhân ngoại ngữ – tiếng Anh', 'loai': 'NGOAI_NGU', 'bac': 5, 'nhom': 'VAN_BANG', 'ngon_ngu': 'Anh', 'vo_thoi_han': True},
    18: {'id': 18, 'ten_danh_muc': 'UDCNTT nâng cao (cũ)', 'loai': 'TIN_HOC', 'bac': 2, 'is_active': False},
    19: {'id': 19, 'ten_danh_muc': 'TOEFL iBT 42–71', 'loai': 'NGOAI_NGU', 'bac': 3, 'nhom': 'TOEFL_IBT', 'ngon_ngu': 'Anh'},
}


def shared(tieu_chi=None, cfg=None):
    return {'dots': DOTS, 'danh_muc': DANH_MUC, 'tieu_chi': tieu_chi or [],
            'cfg': cfg or CauHinhCanhBao(nam_thu_canh_bao=3, so_lan_truot=2, thang_sap_het_han=6, canh_bao_nam_cuoi=True)}


def sv(**kw):
    base = {'id': 1, 'ma_sv': '2121050001', 'khoa_hoc': 'K66', 'nam_nhap_hoc': 2021, 'chuong_trinh': 'DAI_TRA',
            'nganh_id': None, 'loai_nganh': 'THUONG', 'thoi_gian_dao_tao_nam': 4.0,
            'da_mien_cdr': False, 'mien_ngoai_ngu': False, 'mien_tin_hoc': False, 'ly_do_mien': ''}
    base.update(kw)
    return base


def thi(mon, dot, diem, dat, xep_loai=''):
    return {'mon_thi': mon, 'dot_thi': dot, 'diem_tong': diem, 'ket_qua_dat': dat, 'xep_loai': xep_loai}


class HelperTests(TestCase):
    def test_add_months_cuoi_thang(self):
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))
        self.assertEqual(add_months(date(2021, 11, 1), 60), date(2026, 11, 1))

    def test_bac_tu_xep_loai(self):
        self.assertEqual(bac_tu_xep_loai('Đạt Bậc 4'), 4)
        self.assertIsNone(bac_tu_xep_loai('Đạt'))


class TieuChiTests(TestCase):
    TC = [
        {'id': 1, 'ten': 'Đại trà', 'chuong_trinh': 'DAI_TRA', 'loai_nganh': '', 'nganh_id': None, 'khoa_tu': None, 'khoa_den': None, 'bac_ngoai_ngu': 3},
        {'id': 2, 'ten': 'CLC', 'chuong_trinh': 'CLC', 'loai_nganh': '', 'nganh_id': None, 'khoa_tu': None, 'khoa_den': None, 'bac_ngoai_ngu': 4},
        {'id': 3, 'ten': 'NNA', 'chuong_trinh': '', 'loai_nganh': 'NGON_NGU_ANH', 'nganh_id': None, 'khoa_tu': None, 'khoa_den': None, 'bac_ngoai_ngu': 5},
        {'id': 4, 'ten': 'Ngành 9 từ K68', 'chuong_trinh': '', 'loai_nganh': '', 'nganh_id': 9, 'khoa_tu': 68, 'khoa_den': None, 'bac_ngoai_ngu': 4},
    ]

    def test_uu_tien_nganh_loai_nganh_chuong_trinh(self):
        self.assertEqual(chon_tieu_chi(sv(), self.TC)['bac_ngoai_ngu'], 3)
        self.assertEqual(chon_tieu_chi(sv(chuong_trinh='CLC'), self.TC)['bac_ngoai_ngu'], 4)
        self.assertEqual(chon_tieu_chi(sv(loai_nganh='NGON_NGU_ANH'), self.TC)['bac_ngoai_ngu'], 5)
        self.assertEqual(chon_tieu_chi(sv(nganh_id=9, khoa_hoc='K68'), self.TC)['ten'], 'Ngành 9 từ K68')

    def test_khoang_khoa(self):
        # K66 nằm ngoài "từ K68" -> rơi về tiêu chí chương trình
        self.assertEqual(chon_tieu_chi(sv(nganh_id=9, khoa_hoc='K66'), self.TC)['ten'], 'Đại trà')

    def test_khong_co_tieu_chi_dung_mac_dinh(self):
        self.assertEqual(chon_tieu_chi(sv(), [])['bac_ngoai_ngu'], 3)


class EngineTests(TestCase):
    def test_dat_ca_hai_qua_ky_kiem_tra(self):
        r = evaluate(sv(), [thi('CDR_NGOAI_NGU', 1, 92, True), thi('CDR_TIN_HOC', 4, 70, True)], [], shared(), TODAY)
        self.assertTrue(r['dat_chuan_dau_ra'])
        self.assertEqual(r['han_nn'], '2030-11-01')        # 60 tháng từ ngày QĐ công nhận
        self.assertEqual(r['han_th'], '2031-03-01')        # chưa có QĐ -> từ ngày kết thúc đợt

    def test_moc_phai_dat_theo_khoa(self):
        self.assertEqual(evaluate(sv(khoa_hoc='K69'), [], [], shared(), TODAY)['moc_cdr'], 'Trước khi nhận ĐA/KL')
        self.assertEqual(evaluate(sv(khoa_hoc='K66'), [], [], shared(), TODAY)['moc_cdr'], 'Trước khi công nhận tốt nghiệp')

    def test_ket_qua_qua_60_thang_het_han(self):
        r = evaluate(sv(), [thi('CDR_NGOAI_NGU', 2, 95, True)], [], shared(), TODAY)
        self.assertEqual(r['trang_thai_nn'], 'HET_HAN')
        self.assertFalse(r['dat_nn'])
        self.assertEqual(r['muc_do'], 'HIGH')

    def test_thi_thu_khong_tinh(self):
        r = evaluate(sv(), [thi('CDR_NGOAI_NGU', 3, 99, True)], [], shared(), TODAY)
        self.assertEqual(r['trang_thai_nn'], 'CHUA_THI')

    def test_vang_thi_khong_tinh_luot(self):
        r = evaluate(sv(), [thi('CDR_NGOAI_NGU', 1, None, False, 'Vắng thi')], [], shared(), TODAY)
        self.assertEqual(r['so_lan_thi_nn'], 0)

    def test_ky_kiem_tra_chi_bac_3_khong_du_cho_clc(self):
        tc = [{'id': 2, 'ten': 'CLC', 'chuong_trinh': 'CLC', 'loai_nganh': '', 'nganh_id': None, 'khoa_tu': None,
               'khoa_den': None, 'bac_ngoai_ngu': 4, 'yeu_cau_tin_hoc': True, 'hieu_luc_thang': 60}]
        r = evaluate(sv(chuong_trinh='CLC'), [thi('CDR_NGOAI_NGU', 1, 92, True)], [], shared(tc), TODAY)
        self.assertFalse(r['dat_nn'])
        r = evaluate(sv(chuong_trinh='CLC'), [thi('CDR_NGOAI_NGU', 1, 92, True, 'Đạt bậc 4')], [], shared(tc), TODAY)
        self.assertTrue(r['dat_nn'])

    def test_chung_chi_bac_va_home_edition(self):
        cc_ok = {'danh_muc': DANH_MUC[10], 'trang_thai': 'DAT', 'ngay_cap': '2025-05-01', 'ngay_het_han': None, 'hinh_thuc_thi': ''}
        cc_home = dict(cc_ok, hinh_thuc_thi='IELTS Home Edition')
        self.assertTrue(evaluate(sv(), [], [cc_ok], shared(), TODAY)['dat_nn'])
        self.assertFalse(evaluate(sv(), [], [cc_home], shared(), TODAY)['dat_nn'])
        r = evaluate(sv(), [], [cc_ok], shared(), TODAY)
        self.assertEqual(r['han_nn'], '2030-05-01')          # không ghi hạn -> 60 tháng từ ngày cấp

    def cc(self, dm, ngay='2026-06-01', diem=None, **kw):
        d = {'danh_muc': DANH_MUC[dm], 'trang_thai': 'DAT', 'ngay_cap': ngay, 'ngay_het_han': None, 'hinh_thuc_thi': '', 'diem_so': diem}
        d.update(kw)
        return d

    def test_toeic_2_ky_nang_chi_den_k68(self):
        self.assertTrue(evaluate(sv(khoa_hoc='K68', nam_nhap_hoc=2023), [], [self.cc(14)], shared(), TODAY)['dat_nn'])
        self.assertFalse(evaluate(sv(khoa_hoc='K69', nam_nhap_hoc=2024), [], [self.cc(14)], shared(), TODAY)['dat_nn'])

    def test_cong_nhan_tu_ngay(self):
        self.assertFalse(evaluate(sv(), [], [self.cc(15, ngay='2026-05-01')], shared(), TODAY)['dat_nn'])
        self.assertTrue(evaluate(sv(), [], [self.cc(15, ngay='2026-06-15')], shared(), TODAY)['dat_nn'])

    def test_danh_muc_ngung_cong_nhan(self):
        self.assertFalse(evaluate(sv(), [], [self.cc(18)], shared(), TODAY)['dat_th'])

    def test_van_bang_khong_het_han(self):
        r = evaluate(sv(), [], [self.cc(17, ngay='2015-06-01')], shared(), TODAY)
        self.assertTrue(r['dat_nn'])
        self.assertIsNone(r['han_nn'])

    def test_tien_tien_so_nguong_diem(self):
        tc = [{'id': 3, 'ten': 'Tiên tiến', 'chuong_trinh': 'TIEN_TIEN', 'loai_nganh': '', 'nganh_id': None, 'khoa_tu': None,
               'khoa_den': None, 'bac_ngoai_ngu': 4, 'yeu_cau_tin_hoc': True, 'hieu_luc_thang': 60,
               'nguong_chung_chi': {'IELTS': 5.5, 'TOEIC': 660, 'TOEFL_ITP': 550, 'TOEFL_IBT': 65}}]
        tt = sv(chuong_trinh='TIEN_TIEN')
        self.assertFalse(evaluate(tt, [], [self.cc(13, diem=620)], shared(tc), TODAY)['dat_nn'])   # bậc 4 nhưng < 660
        self.assertTrue(evaluate(tt, [], [self.cc(13, diem=680)], shared(tc), TODAY)['dat_nn'])
        self.assertTrue(evaluate(tt, [], [self.cc(19, diem=66)], shared(tc), TODAY)['dat_nn'])     # iBT 66 ≥ 65
        self.assertFalse(evaluate(tt, [thi('CDR_NGOAI_NGU', 1, 95, True)], [], shared(tc), TODAY)['dat_nn'])

    def test_nganh_ngon_ngu_trung_can_tieng_trung(self):
        tc = [{'id': 5, 'ten': 'NNTQ', 'chuong_trinh': '', 'loai_nganh': 'NGON_NGU_TRUNG', 'nganh_id': None, 'khoa_tu': None,
               'khoa_den': None, 'bac_ngoai_ngu': 5, 'yeu_cau_tin_hoc': True, 'hieu_luc_thang': 60, 'ngon_ngu_yeu_cau': 'Trung'}]
        nt = sv(loai_nganh='NGON_NGU_TRUNG')
        self.assertFalse(evaluate(nt, [], [self.cc(17)], shared(tc), TODAY)['dat_nn'])            # bằng tiếng Anh bậc 5
        self.assertTrue(evaluate(nt, [], [self.cc(16)], shared(tc), TODAY)['dat_nn'])             # HSK 5

    def test_chung_chi_cho_duyet_khong_tinh_dat(self):
        cc = {'danh_muc': 12, 'trang_thai': 'CHO', 'ngay_cap': '2026-01-01'}
        r = evaluate(sv(), [], [cc], shared(), TODAY)
        self.assertFalse(r['dat_th'])
        self.assertTrue(r['cc_th_cho_duyet'])

    def test_mien(self):
        r = evaluate(sv(mien_ngoai_ngu=True, ly_do_mien='Bằng ĐH NNA'), [thi('CDR_TIN_HOC', 4, 70, True)], [], shared(), TODAY)
        self.assertEqual(r['trang_thai_nn'], 'MIEN')
        self.assertTrue(r['dat_chuan_dau_ra'])

    def test_khong_yeu_cau_tin_hoc(self):
        tc = [{'id': 5, 'ten': 'VB2', 'chuong_trinh': 'DAI_TRA', 'loai_nganh': '', 'nganh_id': None, 'khoa_tu': None,
               'khoa_den': None, 'bac_ngoai_ngu': 3, 'yeu_cau_tin_hoc': False, 'hieu_luc_thang': 60}]
        r = evaluate(sv(), [thi('CDR_NGOAI_NGU', 1, 92, True)], [], shared(tc), TODAY)
        self.assertEqual(r['trang_thai_th'], 'KHONG_YEU_CAU')
        self.assertTrue(r['dat_chuan_dau_ra'])

    def test_muc_nguy_co(self):
        nam3 = sv(khoa_hoc='K69', nam_nhap_hoc=2024)                       # năm thứ 3, chưa thi
        self.assertEqual(evaluate(nam3, [], [], shared(), TODAY)['muc_do'], 'LOW')
        truot = [thi('CDR_NGOAI_NGU', 1, 60, False), thi('CDR_NGOAI_NGU', 5, 70, False)]
        self.assertEqual(evaluate(sv(khoa_hoc='K69', nam_nhap_hoc=2024), truot, [], shared(), TODAY)['muc_do'], 'MEDIUM')
        nam_cuoi = sv(khoa_hoc='K67', nam_nhap_hoc=2022)                     # năm thứ 5 > 4 năm
        r = evaluate(nam_cuoi, [], [], shared(), TODAY)
        self.assertEqual(r['muc_do'], 'HIGH')
        self.assertTrue(r['nam_cuoi'])
        # nguy cơ xét riêng từng chuẩn
        r = evaluate(nam_cuoi, [thi('CDR_NGOAI_NGU', 1, 92, True)], [], shared(), TODAY)
        self.assertEqual((r['nhom_nn'], r['nhom_th'], r['nguy_co_nn'], r['muc_do_th']), ('DAT', 'CHUA_THI', False, 'HIGH'))
        self.assertEqual(r['ly_do_th'][0], 'Năm cuối chưa đạt CĐR CNTT')
        self.assertEqual(r['ly_do_nn'], [])
        nam1 = sv(khoa_hoc='K71', nam_nhap_hoc=2026)
        self.assertFalse(evaluate(nam1, [], [], shared(), TODAY)['nguy_co'])

    def test_sap_het_han(self):
        dots = {**DOTS, 6: {'id': 6, 'ten_dot': 'Cũ', 'ngay_ket_thuc': '2021-12-31', 'thi_thu': False}}
        sh = shared()
        sh['dots'] = dots
        r = evaluate(sv(khoa_hoc='K69', nam_nhap_hoc=2024), [thi('CDR_NGOAI_NGU', 6, 91, True)], [], sh, TODAY)
        self.assertTrue(r['dat_nn'])
        self.assertEqual(r['muc_do'], 'MEDIUM')


def token(role, **claims):
    t = AccessToken()
    t['user_id'] = 1
    t['role'] = role
    for k, v in claims.items():
        t[k] = v
    return f'Bearer {t}'


class ApiScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.k1 = Khoa.objects.create(ma_khoa='K1', ten_khoa='Khoa CNTT')
        cls.k2 = Khoa.objects.create(ma_khoa='K2', ten_khoa='Khoa Mỏ')
        cls.ng = NganhDaoTao.objects.create(ten_nganh='KTPM', khoa=cls.k1)
        cls.a = SinhVien.objects.create(ma_sv='2121050001', ho_ten='A', khoa=cls.k1, nganh=cls.ng, khoa_hoc='K66', nam_nhap_hoc=2021, lop='CNTT66A')
        cls.b = SinhVien.objects.create(ma_sv='2121050002', ho_ten='B', khoa=cls.k2, khoa_hoc='K67', nam_nhap_hoc=2022, lop='MO67B')
        TieuChiCDR.objects.create(ten='Đại trà', chuong_trinh='DAI_TRA', bac_ngoai_ngu=3)

    def setUp(self):
        self.client = APIClient()
        cdr_engine.clear_cache()
        p1 = mock.patch.object(cdr_engine, 'load_records', return_value=({}, {}, {}))
        p2 = mock.patch.object(cdr_engine, '_get_json', return_value=[])
        p1.start(); p2.start()
        self.addCleanup(mock.patch.stopall)

    def test_khong_token_bi_tu_choi(self):
        self.assertEqual(self.client.get('/api/sinhvien/').status_code, 401)

    def test_cvht_chi_sua_xoa_ghi_chu_cua_minh(self):
        from .models import GhiChuTuVan
        g = GhiChuTuVan.objects.create(sinh_vien=self.a, noi_dung='Của người khác', nguoi_tao='cvht_khac', vai_tro='teacher')
        self.client.credentials(HTTP_AUTHORIZATION=token('teacher', lops=['CNTT66A'], username='cvht1'))
        self.assertEqual(self.client.patch(f'/api/ghi-chu-tu-van/{g.id}/', {'noi_dung': 'sửa'}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(f'/api/ghi-chu-tu-van/{g.id}/').status_code, 403)
        r = self.client.post('/api/ghi-chu-tu-van/', {'sinh_vien': self.a.id, 'noi_dung': 'Của tôi',
                                                     'nguoi_tao': 'quan_tri_gia'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        moi = GhiChuTuVan.objects.get(pk=r.json()['id'])
        self.assertTrue(moi.nguoi_tao.endswith('(cvht1)'))                 # không giả được tài khoản ghi
        self.assertEqual(self.client.delete(f'/api/ghi-chu-tu-van/{moi.id}/').status_code, 204)

    def test_pham_vi_ids_theo_vai_tro(self):
        def ids(tok):
            self.client.credentials(HTTP_AUTHORIZATION=tok)
            return set(self.client.get('/api/sinhvien/pham-vi-ids/').json()['ids'])
        self.assertEqual(ids(token('khoa', khoa_id=self.k1.id)), {self.a.id})
        self.assertEqual(ids(token('teacher', lops=['MO67B'])), {self.b.id})
        self.assertEqual(ids(token('teacher')), set())                       # CVHT chưa được gán lớp: không thấy ai
        self.assertEqual(ids(token('staff')), {self.a.id, self.b.id})

    def test_token_sinh_vien_bi_tu_choi(self):
        self.client.credentials(HTTP_AUTHORIZATION=token('student'))
        self.assertEqual(self.client.get('/api/sinhvien/').status_code, 403)

    def test_admin_thay_tat_ca(self):
        self.client.credentials(HTTP_AUTHORIZATION=token('admin'))
        r = self.client.get('/api/sinhvien/bulk-cdr-status/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['count'], 2)

    def test_can_bo_khoa_chi_thay_khoa_minh(self):
        self.client.credentials(HTTP_AUTHORIZATION=token('khoa', khoa_id=self.k1.id))
        self.assertEqual([x['ma_sv'] for x in self.client.get('/api/sinhvien/').json()], ['2121050001'])
        self.assertEqual(self.client.get(f'/api/sinhvien/{self.b.id}/cdr-status/').status_code, 404)

    def test_cvht_chi_thay_lop_phu_trach_va_ghi_chu(self):
        self.client.credentials(HTTP_AUTHORIZATION=token('teacher', lops=['MO67B'], username='cvht'))
        r = self.client.get('/api/sinhvien/bulk-cdr-status/')
        self.assertEqual([x['ma_sv'] for x in r.json()['results']], ['2121050002'])
        ok = self.client.post('/api/ghi-chu-tu-van/', {'sinh_vien': self.b.id, 'noi_dung': 'Nhắc thi'}, format='json')
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(GhiChuTuVan.objects.get().nguoi_tao, 'cvht')
        ngoai = self.client.post('/api/ghi-chu-tu-van/', {'sinh_vien': self.a.id, 'noi_dung': 'x'}, format='json')
        self.assertEqual(ngoai.status_code, 403)

    def test_vai_tro_chi_doc_khong_sua_duoc(self):
        self.client.credentials(HTTP_AUTHORIZATION=token('phong_dt'))
        self.assertEqual(self.client.get('/api/sinhvien/').status_code, 200)
        self.assertEqual(self.client.patch(f'/api/sinhvien/{self.a.id}/', {'ho_ten': 'X'}, format='json').status_code, 403)

    def test_thong_ke_nhom_theo_lop(self):
        self.client.credentials(HTTP_AUTHORIZATION=token('service'))
        r = self.client.get('/api/cdr/thong-ke/?nhom_theo=lop').json()
        self.assertEqual(r['tong']['tong'], 2)
        self.assertEqual(sorted(g['nhom'] for g in r['nhom']), ['CNTT66A', 'MO67B'])

    def test_cau_hinh_canh_bao(self):
        self.client.credentials(HTTP_AUTHORIZATION=token('staff'))
        r = self.client.patch('/api/cdr/canh-bao/cau-hinh/', {'so_lan_truot': 3}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(CauHinhCanhBao.get().so_lan_truot, 3)
