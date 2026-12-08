"""Kiểm thử giao diện Danh sách CĐR gửi Phòng ĐT + xét theo mốc trên Gateway (Student / Report Service được giả lập).
Trung tâm lập + chốt; Phòng ĐT chỉ xem danh sách đã gửi; mở khóa chỉ Quản trị.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users"""
from unittest import mock

from django.test import TestCase

from users.tests import make_user

PW = 'Trung#Tam2026'


def tao(username, role, **kw):
    u = make_user(username, role, **kw)
    u.set_password(PW)
    u.save()
    return u


def resp(status=200, data=None, content=b''):
    r = mock.Mock(status_code=status, content=content, headers={})
    r.json = lambda: data
    return r


DOT_MO = {'id': 7, 'ten': 'Giao ĐA/KL HK2 2026-2027 – K69', 'loai_moc': 'DA_KL', 'ten_loai_moc': 'Xét nhận đồ án / khóa luận',
          'ngay_xet': '2026-12-15', 'khoa_hoc': 'K69', 'khoa': None, 'ten_khoa': '', 'nganh': None, 'ten_nganh': '',
          'chuong_trinh': '', 'lop': '', 'can_cu': 'TB 123/ĐT', 'ghi_chu': '', 'trang_thai': 'DANG_MO',
          'ten_trang_thai': 'Đang rà soát', 'nguoi_tao': 'phongdt', 'tao_luc': '2026-12-08T08:00:00+07:00',
          'nguoi_chot': '', 'chot_luc': None, 'so_sv': 0, 'so_dat': 0,
          'lich_su': [{'id': 1, 'hanh_dong': 'TAO', 'ten_hanh_dong': 'Tạo đợt', 'nguoi': 'phongdt', 'vai_tro': 'phong_dt',
                       'luc': '2026-12-08T08:00:00+07:00', 'ly_do': '', 'nguoi_duyet': '', 'so_sv': None, 'so_dat': None}]}
DOT_CHOT = dict(DOT_MO, trang_thai='DA_CHOT', ten_trang_thai='Đã chốt', nguoi_chot='phongdt',
                chot_luc='2026-12-16T09:30:00+07:00', so_sv=2, so_dat=1,
                lich_su=[{'id': 2, 'hanh_dong': 'CHOT', 'ten_hanh_dong': 'Chốt danh sách', 'nguoi': 'phongdt', 'vai_tro': 'phong_dt',
                          'luc': '2026-12-16T09:30:00+07:00', 'ly_do': '', 'nguoi_duyet': '', 'so_sv': 2, 'so_dat': 1}] + DOT_MO['lich_su'])
ROWS = [
    {'id': 1, 'ma_sv': '2421050001', 'ho_ten': 'Nguyễn An', 'lop': 'DCCTKT69A', 'khoa_hoc': 'K69', 'chuong_trinh': 'CLC',
     'ten_khoa': 'Khoa CNTT', 'ten_nganh': 'Kỹ thuật phần mềm', 'moc_ten': 'Xét nhận ĐA/KL',
     'tieu_chi': 'Chất lượng cao – Bậc 4', 'bac_yeu_cau_ngoai_ngu': 3, 'trang_thai_nn': 'DAT', 'trang_thai_nn_label': 'Đạt',
     'hinh_thuc_nn': 'Kỳ kiểm tra của Trung tâm', 'nguon_nn': 'Kỳ kiểm tra CĐR NN Đợt I', 'qd_nn': '1234/QĐ-MĐC, 01/11/2025',
     'han_nn': '2030-11-01', 'bao_luu_nn': '', 'trang_thai_th': 'DAT', 'trang_thai_th_label': 'Đạt', 'hinh_thuc_th': 'Chứng chỉ',
     'nguon_th': 'Chứng chỉ MOS', 'qd_th': '', 'han_th': None, 'bao_luu_th': '', 'ho_so_cho': '', 'dat_chuan_dau_ra': True},
    {'id': 2, 'ma_sv': '2421050002', 'ho_ten': 'Trần Bình', 'lop': 'DCDC69', 'khoa_hoc': 'K69', 'chuong_trinh': 'DAI_TRA',
     'ten_khoa': 'Khoa Địa chất', 'ten_nganh': None, 'moc_ten': 'Xét nhận ĐA/KL',
     'tieu_chi': 'Đại trà', 'bac_yeu_cau_ngoai_ngu': 3, 'trang_thai_nn': 'CHUA_THI', 'trang_thai_nn_label': 'Chưa thi',
     'hinh_thuc_nn': '', 'nguon_nn': '', 'qd_nn': '', 'han_nn': None, 'bao_luu_nn': 'Nghe, Đọc (đến 01/06/2027)',
     'trang_thai_th': 'CHUA_THI', 'trang_thai_th_label': 'Chưa thi', 'hinh_thuc_th': '', 'nguon_th': '', 'qd_th': '',
     'han_th': None, 'bao_luu_th': '', 'ho_so_cho': 'Chứng chỉ NN chờ xác thực', 'dat_chuan_dau_ra': False},
]


class _Base(TestCase):
    dot = DOT_MO
    nguon = 'truc_tiep'
    an_ban_nhap = False         # giả lập Student Service ẩn danh sách đang lập với người ngoài Trung tâm
    nguon_loi = []              # giả lập Exam / Certificate Service không phản hồi

    def setUp(self):
        self.calls = []
        p1 = mock.patch('gateway.cdr_views.call_api', side_effect=self.fake_api)
        p2 = mock.patch('gateway.cdr_views._cached_get_json', return_value=[])
        p1.start()
        p2.start()
        self.addCleanup(mock.patch.stopall)

    def fake_api(self, request, method, url, data=None, files=None, params=None):
        self.calls.append((method, url, data, params))
        if url.endswith('/ket-qua/'):
            return resp(200, {'dot': self.dot, 'nguon': self.nguon, 'tong': 2, 'du': 1, 'chua': 1, 'count': 2, 'results': ROWS,
                              'canh_bao_nguon': self.nguon_loi})
        if url.endswith('cdr/dot-xet/7/') and method == 'GET':
            if self.an_ban_nhap:
                return resp(404, {'error': 'Danh sách này Trung tâm chưa chốt gửi.'})
            return resp(200, self.dot)
        if url.endswith('cdr/dot-xet/') and method == 'GET':
            return resp(200, {'count': 1, 'results': [self.dot]})
        if url.endswith('cdr/dot-xet/') and method == 'POST':
            return resp(201, dict(DOT_MO, id=9))
        if url.endswith('/chot/'):
            return resp(200, DOT_CHOT)
        if url.endswith('/mo-khoa/'):
            return resp(200, DOT_MO)
        if 'xet-cdr/dot/' in url:
            return resp(200, content=b'PK-xlsx')
        if 'bulk-cdr-status' in url:
            return resp(200, {'count': 2, 'results': ROWS, 'canh_bao_nguon': self.nguon_loi})
        if 'canhbao/gui-hang-loat' in url:
            return resp(201, {'created': 2, 'skipped': 0, 'dot_gui': 'x'})
        if 'tieu-chi' in url:
            return resp(201 if method == 'POST' else 200, [] if method == 'GET' else {'id': 1})
        return resp(200, {})

    def login(self, role, **kw):
        tao(f'u_{role}', role, **kw)
        self.client.login(username=f'u_{role}', password=PW)

    def urls(self, method=None):
        return [c[1] for c in self.calls if method is None or c[0] == method]


class DanhSachTests(_Base):
    def test_can_bo_khoa_xem_duoc_nhung_khong_tao(self):
        self.login('khoa', khoa_id=3)
        r = self.client.get('/admin/dot-xet-cdr/')
        self.assertContains(r, 'Giao ĐA/KL HK2 2026-2027 – K69')
        self.assertNotContains(r, 'data-bs-target="#dotModal"')
        r = self.client.post('/admin/dot-xet-cdr/', {'ten': 'X', 'loai_moc': 'DA_KL', 'ngay_xet': '2026-12-15'})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(any(u.endswith('cdr/dot-xet/') for u in self.urls('POST')))

    def test_phong_dt_khong_lap_danh_sach(self):
        self.login('phong_dt')
        self.assertNotContains(self.client.get('/admin/dot-xet-cdr/'), 'data-bs-target="#dotModal"')
        self.client.post('/admin/dot-xet-cdr/', {'ten': 'X', 'loai_moc': 'DA_KL', 'ngay_xet': '2026-12-15'})
        self.assertFalse(any(u.endswith('cdr/dot-xet/') for u in self.urls('POST')))

    def test_trung_tam_lap_danh_sach_chuyen_sang_chi_tiet(self):
        self.login('staff')
        self.assertContains(self.client.get('/admin/dot-xet-cdr/'), 'data-bs-target="#dotModal"')
        r = self.client.post('/admin/dot-xet-cdr/', {'ten': 'Giao ĐA/KL', 'loai_moc': 'DA_KL', 'ngay_xet': '2026-12-15',
                                                     'khoa_hoc': 'K69', 'can_cu': 'TB 123'})
        self.assertEqual(r['Location'], '/admin/dot-xet-cdr/9/')
        post = next(c for c in self.calls if c[0] == 'POST')
        self.assertEqual((post[2]['ten'], post[2]['loai_moc'], post[2]['khoa_hoc'], post[2]['khoa']), ('Giao ĐA/KL', 'DA_KL', 'K69', None))

    def test_sinh_vien_khong_vao_duoc(self):
        self.login('student')
        self.assertEqual(self.client.get('/admin/dot-xet-cdr/').status_code, 403)


class ChiTietDangMoTests(_Base):
    def test_hien_danh_sach_cot_moi_va_nut_chot(self):
        self.login('staff')
        r = self.client.get('/admin/dot-xet-cdr/7/')
        self.assertContains(r, 'Đang lập – chỉ Trung tâm thấy')
        self.assertContains(r, 'Chốt &amp; gửi Phòng ĐT')
        self.assertContains(r, 'QĐ 1234/QĐ-MĐC, 01/11/2025')
        self.assertContains(r, 'Bảo lưu: Nghe, Đọc (đến 01/06/2027)')
        self.assertContains(r, 'Chứng chỉ NN chờ xác thực')
        self.assertContains(r, 'Hạn 01/11/2030')
        self.assertContains(r, 'Xoá danh sách')
        self.assertNotContains(r, 'id="moKhoaModal"')

    def test_chot_chi_xet_cdr_roles(self):
        self.login('teacher', lop_phu_trach='DCCTKT69A')
        self.client.post('/admin/dot-xet-cdr/7/chot/')
        self.assertFalse(any(u.endswith('/chot/') for u in self.urls()))
        self.client.logout()
        self.login('phong_dt')
        self.client.post('/admin/dot-xet-cdr/7/chot/')
        self.assertFalse(any(u.endswith('/chot/') for u in self.urls()))
        self.client.logout()
        self.login('staff')
        r = self.client.post('/admin/dot-xet-cdr/7/chot/')
        self.assertEqual(r['Location'], '/admin/dot-xet-cdr/7/')
        self.assertTrue(any(u.endswith('cdr/dot-xet/7/chot/') for u in self.urls('POST')))
        self.assertIn('1/2 sinh viên đủ điều kiện', ' '.join(str(m) for m in r.wsgi_request._messages))

    def test_loc_va_xuat_excel(self):
        self.login('staff')
        self.client.get('/admin/dot-xet-cdr/7/?trang_thai=chua&search=Bình')
        kq = next(c for c in self.calls if c[1].endswith('/ket-qua/'))
        self.assertEqual(kq[3], {'trang_thai': 'chua', 'search': 'Bình'})
        r = self.client.get('/admin/dot-xet-cdr/7/export/')
        self.assertEqual(r.content, b'PK-xlsx')
        self.assertTrue(any(u.endswith('xet-cdr/dot/7/') for u in self.urls()))


class ChiTietDaChotTests(_Base):
    dot = DOT_CHOT
    nguon = 'chot'

    def test_phong_dt_xem_ban_da_gui_khong_sua(self):
        self.login('phong_dt')
        r = self.client.get('/admin/dot-xet-cdr/7/')
        self.assertContains(r, 'Bản đã gửi Phòng Đào tạo')
        self.assertContains(r, 'Xuất Excel')
        self.assertNotContains(r, 'id="moKhoaModal"')
        self.assertNotContains(r, 'action="/admin/dot-xet-cdr/7/chot/"')
        self.assertNotContains(r, 'Xoá danh sách')

    def test_chi_quan_tri_mo_khoa(self):
        for role in ('staff', 'phong_dt'):
            self.login(role)
            self.assertNotContains(self.client.get('/admin/dot-xet-cdr/7/'), 'id="moKhoaModal"')
            self.client.post('/admin/dot-xet-cdr/7/mo-khoa/', {'ly_do': 'a', 'nguoi_duyet': 'b'})
            self.client.logout()
        self.assertFalse(any(u.endswith('/mo-khoa/') for u in self.urls()))
        self.login('admin')
        self.assertContains(self.client.get('/admin/dot-xet-cdr/7/'), 'id="moKhoaModal"')

    def test_mo_khoa_gui_ly_do_nguoi_duyet(self):
        self.login('admin')
        self.client.post('/admin/dot-xet-cdr/7/mo-khoa/', {'ly_do': 'Bổ sung chứng chỉ', 'nguoi_duyet': 'TP Đào tạo'})
        c = next(c for c in self.calls if c[1].endswith('/mo-khoa/'))
        self.assertEqual(c[2], {'ly_do': 'Bổ sung chứng chỉ', 'nguoi_duyet': 'TP Đào tạo'})


class XetNhanhVaTieuChiTests(_Base):
    def test_ra_soat_nhanh_chuyen_moc_va_ngay_xet(self):
        self.login('phong_dt')
        r = self.client.get('/admin/xet-tot-nghiep/?moc=TOT_NGHIEP&ngay_xet=2027-06-30')
        self.assertContains(r, 'name="moc"')
        bulk = next(c for c in self.calls if 'bulk-cdr-status' in c[1])
        self.assertEqual((bulk[3]['moc'], bulk[3]['ngay_xet']), ('TOT_NGHIEP', '2027-06-30'))

    def test_luu_tieu_chi_gui_truong_moc_va_tien_tien(self):
        self.login('staff')
        self.client.post('/admin/tieu-chi/', {'ten': 'CLC', 'chuong_trinh': 'CLC', 'bac_ngoai_ngu': '4',
                                              'bac_ngoai_ngu_moc_dakl': '3', 'tinh_ky_thi_trung_tam': 'on',
                                              'yeu_cau_tin_hoc': 'on', 'is_active': 'on'})
        post = next(c for c in self.calls if c[0] == 'POST' and 'tieu-chi' in c[1])
        self.assertEqual((post[2]['bac_ngoai_ngu_moc_dakl'], post[2]['tinh_ky_thi_trung_tam'], post[2]['chi_chung_chi_tien_tien']),
                         ('3', True, False))


class BanNhapAnVoiPhongDtTests(_Base):
    an_ban_nhap = True

    def test_phong_dt_mo_ban_nhap_bi_chuyen_ve_danh_sach(self):
        self.login('phong_dt')
        r = self.client.get('/admin/dot-xet-cdr/7/', follow=True)
        self.assertEqual(r.redirect_chain[-1][0], '/admin/dot-xet-cdr/')
        self.assertContains(r, 'Danh sách này Trung tâm chưa chốt gửi.')


class ThieuNguonDuLieuTests(_Base):
    nguon_loi = ['Exam Service (kết quả thi, bảo lưu)']

    def test_danh_sach_dang_lap_bao_thieu_va_khoa_nut_chot(self):
        self.login('staff')
        r = self.client.get('/admin/dot-xet-cdr/7/')
        self.assertContains(r, 'Thiếu dữ liệu:')
        self.assertContains(r, 'title="Thiếu dữ liệu – chưa chốt được"')

    def test_ra_soat_nhanh_bao_thieu(self):
        self.login('staff')
        self.assertContains(self.client.get('/admin/xet-tot-nghiep/?khoa_hoc=K69'), 'Exam Service (kết quả thi, bảo lưu)')

    def test_khong_gui_canh_bao_khi_thieu_du_lieu(self):
        self.login('staff')
        self.client.post('/admin/gui-canh-bao/', {'doi_tuong': 'nguy_co', 'noi_dung': 'Chào {ho_ten}', 'tieu_de': 'CĐR'})
        self.assertFalse(any('gui-hang-loat' in u for u in self.urls()))
        self.client.post('/admin/gui-canh-bao/', {'ids': ['1'], 'noi_dung': 'Chào {ho_ten}', 'tieu_de': 'CĐR'})
        self.assertFalse(any('gui-hang-loat' in u for u in self.urls()))


class DuNguonGuiCanhBaoTests(_Base):
    def test_gui_binh_thuong(self):
        self.login('staff')
        self.client.post('/admin/gui-canh-bao/', {'doi_tuong': 'nguy_co', 'noi_dung': 'Chào {ho_ten}', 'tieu_de': 'CĐR'})
        self.assertTrue(any('gui-hang-loat' in u for u in self.urls()))
