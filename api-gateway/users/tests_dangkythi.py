"""Kiểm thử giao diện đăng ký dự thi CĐR trên Gateway: Cổng sinh viên (mã VietQR, chặn người đã đạt, hủy / hoàn lệ phí)
và trang cán bộ (cấu hình, đối chiếu sao kê, hoàn lệ phí). Dữ liệu exam-service / student-service được giả lập.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users"""
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from users.tests_dangky import PW, resp, tao

DOT = {'id': 9, 'ma_dot': 'DEMO-TH-9', 'ten_dot': 'DEMO Đợt III – CĐR CNTT', 'loai': 'CDR_TH', 'mon': 'CĐR Công nghệ thông tin',
       'cdr': 'th', 'thi_thu': False, 'ngay_bat_dau': '20/01/2027', 'ngay_ket_thuc': '21/01/2027', 'mo_dang_ky': True,
       'dang_mo': True, 'han_dang_ky': '2027-01-10T17:00', 'han_dang_ky_text': '17:00 10/01/2027', 'le_phi': 300000,
       'le_phi_text': '300.000 đồng', 'huong_dan_nop_tien': 'Quét mã QR để nộp.', 'han_hoan_tien': '',
       'han_hoan_text': '17:00 10/01/2027', 'le_phi_bao_luu': 150000, 'le_phi_bao_luu_text': '150.000 đồng',
       'nhan_bao_luu': True, 'cac_dot_bao_luu_text': '', 'ma_toan_phan': 'MS02', 'ma_bao_luu': 'MS04',
       'phan_bao_luu': [{'ma': 'TN', 'ten': 'Phần 1: Trắc nghiệm', 'thi': 'Phần 2: Thực hành'},
                        {'ma': 'TH', 'ten': 'Phần 2: Thực hành', 'thi': 'Phần 1: Trắc nghiệm'}],
       'cac_dot_bao_luu': ['Đợt I năm học 2025-2026', 'Đợt II năm học 2025-2026']}
TK = {'ngan_hang_bin': '970418', 'ngan_hang': 'BIDV', 'so_tai_khoan': '1234567890', 'ten_tai_khoan': 'DEMO', 'du': True,
      'nguoi_cap_nhat': '', 'cac_ngan_hang': [{'bin': '970418', 'ten': 'BIDV'}], 'mau_noi_dung': '{MSSV}.{HOTEN}.{SDT}.{MA}',
      'mau_vi_du': '2121060001.Nguyen Van A.0342453637.MS01', 'tu_mau': [{'ma': '{MSSV}', 'ten': 'MSSV'}]}
ND = '2591050001.Sinh Vien Demo Mot.0900000000.MS02'
QR = '00020101021238540010A00000072701240006970418011012345678900208QRIBFTTA53037045406300000' \
     f'5802VN62490845{ND}63040000'
DK = {'id': 12, 'ma_dang_ky': 'DT00012', 'dot_id': 9, 'ma_sv': '2591050001', 'ho_ten': 'Sinh Viên Demo Một', 'lop': 'DCCTKT70',
      'khoa': 'K70', 'sdt': '0900000000', 'ngay_sinh_text': '02/03/2005', 'ghi_chu': '', 'trang_thai': 'DA_DANG_KY',
      'trang_thai_label': 'Chờ nộp lệ phí', 'ly_do': '', 'nguoi_tao': '', 'nguoi_doi_soat': '', 'ngay_doi_soat_text': '',
      'ngay_dang_ky_text': '08:00 28/12/2026', 'so_tien_da_nop': None, 'so_tien_da_nop_text': '', 'ma_giao_dich': '',
      'so_tien_hoan_text': '', 'ngay_yeu_cau_hoan_text': '', 'ngay_hoan_text': '', 'nguoi_hoan': '',
      'noi_dung_ck': ND, 'dot': DOT, 'huy_duoc': True, 'hoan_duoc': False, 'qr': QR, 'hinh_thuc': 'TOAN_PHAN',
      'hinh_thuc_label': 'Thi đủ các phần', 'bao_luu': False, 'dot_bao_luu': '', 'phan_bao_luu': '', 'phan_bao_luu_label': '',
      'phan_du_thi': 'Tất cả các phần', 'ma_le_phi': 'MS02', 'so_tien_phai_nop': 300000,
      'so_tien_phai_nop_text': '300.000 đồng'}
SV = [{'id': 5, 'ma_sv': '2591050001', 'ho_ten': 'Sinh Viên Demo Một', 'ngay_sinh': '2005-03-02', 'lop': 'DCCTKT70',
       'khoa_hoc': 'K70', 'so_dien_thoai': '0900000000', 'email_truong': ''}]


class DangKyThiSinhVienTests(TestCase):
    def setUp(self):
        tao('2591050001', 'student')
        self.client.login(username='2591050001', password=PW)

    def _cached(self, dat_th=False):
        def f(url, ttl=60, timeout=8):
            return {'check_dat_tin_hoc': dat_th, 'check_dat_ngoai_ngu': False} if 'cdr-status' in url else SV
        return f

    def _tq(self, dang_ky=()):
        return resp(200, {'dot_mo': [DOT], 'dang_ky': list(dang_ky), 'tai_khoan': TK})

    def test_hien_dot_mo_va_form(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=self._tq()) as g:
            r = self.client.get('/dang-ky-thi-cdr/')
        self.assertIn('/dangkythi/sv/2591050001/', g.call_args.args[0])
        self.assertContains(r, 'DEMO Đợt III – CĐR CNTT')
        self.assertContains(r, 'Lệ phí 300.000 đồng')
        self.assertContains(r, '>Đăng ký dự thi</button>')

    def test_da_dat_khong_co_form_va_khong_gui(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached(dat_th=True)), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=self._tq()):
            r = self.client.get('/dang-ky-thi-cdr/')
            self.assertNotContains(r, '>Đăng ký dự thi</button>')
            self.assertContains(r, 'không cần đăng ký thi')
            with mock.patch('gateway.dangkythi_views.requests.post') as p:
                self.client.post('/dang-ky-thi-cdr/', {'dot_id': '9', 'sdt': '0900000000'})
        p.assert_not_called()

    def test_dang_ky_dung_mssv_ho_so_va_chi_dot_dang_mo(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=self._tq()), \
                mock.patch('gateway.dangkythi_views.requests.post', return_value=resp(201, {'message': 'Đã đăng ký'})) as p:
            self.client.post('/dang-ky-thi-cdr/', {'dot_id': '777', 'sdt': '0900000000'})       # đợt không mở
            p.assert_not_called()
            r = self.client.post('/dang-ky-thi-cdr/', {'dot_id': '9', 'sdt': '0900000000', 'ho_ten': 'Người Khác'})
        self.assertIn('/dangkythi/sv/2591050001/dang-ky/9/', p.call_args.args[0])
        self.assertEqual(p.call_args.kwargs['json']['ho_ten'], 'Sinh Viên Demo Một')
        self.assertEqual(p.call_args.kwargs['json']['ngay_sinh'], '2005-03-02')
        self.assertEqual(r['Location'], '/dang-ky-thi-cdr/')

    def test_hien_ma_qr_tai_khoan_va_huy(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=self._tq([DK])):
            r = self.client.get('/dang-ky-thi-cdr/')
        self.assertContains(r, 'DT00012')
        self.assertContains(r, '<svg')
        self.assertContains(r, 'href="data:image/png;base64,')
        self.assertContains(r, 'download="QR_DT00012.png"')
        self.assertContains(r, '1234567890')
        self.assertContains(r, f'<code class="text-break">{ND}</code>')
        self.assertContains(r, 'mã lệ phí <b>MS02</b>')
        self.assertContains(r, '>Hủy đăng ký</button>')
        with mock.patch('gateway.dangkythi_views.requests.post', return_value=resp(200, {'message': 'Đã hủy'})) as p:
            self.client.post('/dang-ky-thi-cdr/12/huy/')
        self.assertIn('/dangkythi/sv/2591050001/huy/12/', p.call_args.args[0])

    def test_form_co_hinh_thuc_bao_luu_va_gui_dung_cau_5_7(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=self._tq()):
            r = self.client.get('/dang-ky-thi-cdr/')
            self.assertContains(r, 'Bảo lưu một phần, thi phần còn lại')
            self.assertContains(r, '<option>Đợt II năm học 2025-2026</option>', html=False)
            self.assertContains(r, 'data-tien="150.000 đồng" data-ma="MS04"')
            self.assertContains(r, 'Thi lại Phần 2: Thực hành')
            with mock.patch('gateway.dangkythi_views.requests.post', return_value=resp(201, {'message': 'OK'})) as p:
                self.client.post('/dang-ky-thi-cdr/', {'dot_id': '9', 'sdt': '0900000000', 'hinh_thuc': 'BAO_LUU',
                                                       'dot_bao_luu': 'Đợt I năm học 2025-2026', 'phan_bao_luu': 'TN'})
                j = p.call_args.kwargs['json']
                self.assertEqual((j['hinh_thuc'], j['dot_bao_luu'], j['phan_bao_luu']),
                                 ('BAO_LUU', 'Đợt I năm học 2025-2026', 'TN'))
                self.client.post('/dang-ky-thi-cdr/', {'dot_id': '9', 'sdt': '0900000000', 'phan_bao_luu': 'TN'})
                self.assertEqual(p.call_args.kwargs['json']['hinh_thuc'], 'TOAN_PHAN')
                self.assertNotIn('phan_bao_luu', p.call_args.kwargs['json'])       # thi đủ: không gửi phần bảo lưu

    def test_qr_bao_luu_hien_so_tien_dong(self):
        bl = dict(DK, hinh_thuc='BAO_LUU', bao_luu=True, dot_bao_luu='Đợt I năm học 2025-2026', phan_bao_luu='TN',
                  phan_bao_luu_label='Phần 1: Trắc nghiệm', phan_du_thi='Phần 2: Thực hành', ma_le_phi='MS04',
                  so_tien_phai_nop=150000, so_tien_phai_nop_text='150.000 đồng',
                  noi_dung_ck='2591050001.Sinh Vien Demo Mot.0900000000.MS04')
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=self._tq([bl])):
            r = self.client.get('/dang-ky-thi-cdr/')
        self.assertContains(r, '<dd class="col-7 mb-1 fw-semibold">150.000 đồng</dd>', html=False)
        self.assertContains(r, 'thi lại <b>Phần 2: Thực hành</b>')
        self.assertContains(r, '0900000000.MS04</code>')

    def test_da_nop_hien_nut_hoan_le_phi(self):
        da_nop = dict(DK, trang_thai='DA_DOI_SOAT', trang_thai_label='Đã nộp lệ phí', qr='', huy_duoc=False, hoan_duoc=True,
                      so_tien_da_nop_text='300.000 đồng', ngay_doi_soat_text='09:00 29/12/2026')
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=self._tq([da_nop])):
            r = self.client.get('/dang-ky-thi-cdr/')
        self.assertContains(r, 'Trung tâm đã nhận lệ phí 300.000 đồng')
        self.assertContains(r, 'Hủy dự thi, đề nghị hoàn lệ phí')
        self.assertNotContains(r, '<svg')


class DangKyThiCanBoTests(TestCase):
    def setUp(self):
        tao('nv1', 'staff')
        self.client.login(username='nv1', password=PW)

    def fake(self, ds=None, them=None):
        def f(request, method, url, data=None, files=None, params=None):
            if url.endswith('dangkythi/dot/'):
                return resp(200, {'dot': [dict(DOT, id=8, mo_dang_ky=False, dang_mo=False, dem={}),
                                          dict(DOT, dem={'DA_DANG_KY': 1})], 'tai_khoan': TK, 'cho_hoan': 2})
            if url.endswith('dangkythi/dot/9/'):
                return resp(200, ds or {'dot': dict(DOT, dem={'DA_DANG_KY': 1, 'ALL': 1}), 'tong': 1, 'rows': [DK]})
            if url.endswith('sinhvien/'):
                return resp(200, SV)
            if url.endswith('cdr-status/'):
                return resp(200, {'check_dat_tin_hoc': bool(them)})
            return resp(200, {'message': 'OK'})
        return f

    def test_trang_mac_dinh_chon_dot_dang_mo(self):
        with mock.patch('gateway.dangkythi_views.call_api', side_effect=self.fake()) as api:
            r = self.client.get('/admin/dang-ky-thi/')
        self.assertTrue(api.call_args_list[1].args[2].endswith('dangkythi/dot/9/'))
        self.assertEqual(api.call_args_list[1].kwargs['params'], {'trang_thai': 'DA_DANG_KY', 'q': '', 'hinh_thuc': ''})
        self.assertContains(r, 'DT00012')
        self.assertContains(r, '2 đăng ký đang <b>chờ hoàn lệ phí</b>')
        self.assertContains(r, 'Tải sao kê để đối chiếu')
        self.assertNotContains(r, 'Chưa nhập <b>tài khoản nhận lệ phí</b>')

    def test_cau_hinh_tai_khoan_va_doi_trang_thai(self):
        with mock.patch('gateway.dangkythi_views.call_api', side_effect=self.fake()) as api:
            self.client.post('/admin/dang-ky-thi/9/cau-hinh/', {'mo_dang_ky': 'on', 'le_phi': '300000',
                                                               'han_dang_ky': '2027-01-10T17:00'})
            self.assertEqual(api.call_args.args[1], 'PATCH')
            self.assertEqual(api.call_args.kwargs['data']['mo_dang_ky'], '1')
            self.client.post('/admin/dang-ky-thi/tai-khoan/', {'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567890'})
            self.assertTrue(api.call_args.args[2].endswith('dangkythi/tai-khoan/'))
            r = self.client.post('/admin/dang-ky-thi/trang-thai/', {'ids': ['12', 'x'], 'trang_thai': 'DA_HOAN_TIEN',
                                                                    'so_tien_hoan': '270000', '_dot': '9'})
            d = api.call_args.kwargs['data']
            self.assertEqual((d['ids'], d['so_tien_hoan']), ('12', '270000'))
            self.assertIn('dot=9', r['Location'])
            self.client.post('/admin/dang-ky-thi/trang-thai/', {'tat_ca': '1', 'trang_thai': 'HUY', 'ly_do': 'Hết hạn',
                                                                '_dot': '9', '_trang_thai': 'DA_DANG_KY'})
            d = api.call_args.kwargs['data']
            self.assertEqual((d['tat_ca'], d['dot_id'], d['trang_thai_loc']), ('1', '9', 'DA_DANG_KY'))

    def test_sua_hinh_thuc_cau_hinh_bao_luu_va_cu_phap(self):
        with mock.patch('gateway.dangkythi_views.call_api', side_effect=self.fake()) as api:
            r = self.client.get('/admin/dang-ky-thi/')
            self.assertContains(r, 'data-sua-ht="12"')
            self.assertContains(r, 'Phải nộp <b>300.000 đồng</b> · MS02')
            self.assertContains(r, 'name="le_phi_bao_luu"')
            self.assertContains(r, 'name="mau_noi_dung"')
            r = self.client.post('/admin/dang-ky-thi/dang-ky/12/hinh-thuc/', {'hinh_thuc': 'BAO_LUU', 'phan_bao_luu': 'TH',
                                                                               'dot_bao_luu': 'Đợt I', '_dot': '9'})
            self.assertEqual(api.call_args.args[1], 'PATCH')
            self.assertTrue(api.call_args.args[2].endswith('dangkythi/dang-ky/12/hinh-thuc/'))
            self.assertEqual(api.call_args.kwargs['data'], {'hinh_thuc': 'BAO_LUU', 'dot_bao_luu': 'Đợt I',
                                                            'phan_bao_luu': 'TH'})
            self.assertIn('dot=9', r['Location'])
            self.client.post('/admin/dang-ky-thi/9/cau-hinh/', {'le_phi': '250000', 'le_phi_bao_luu': '150000',
                                                               'cac_dot_bao_luu': 'Đợt I\nĐợt II'})
            d = api.call_args.kwargs['data']
            self.assertEqual((d['le_phi_bao_luu'], d['cac_dot_bao_luu']), ('150000', 'Đợt I\nĐợt II'))
            self.client.post('/admin/dang-ky-thi/tai-khoan/', {'mau_noi_dung': '{MSSV} {HOTEN} {SDT} {MA}'})
            self.assertEqual(api.call_args.kwargs['data']['mau_noi_dung'], '{MSSV} {HOTEN} {SDT} {MA}')
            self.client.post('/admin/dang-ky-thi/9/them/', {'ma_sv': '2591050001', 'loai': 'CDR_TH', 'hinh_thuc': 'BAO_LUU',
                                                           'phan_bao_luu': 'TN', 'dot_bao_luu': 'Đợt I'})
            self.assertEqual(api.call_args.kwargs['data']['hinh_thuc'], 'BAO_LUU')

    def test_nhap_ho_chan_sinh_vien_da_dat(self):
        with mock.patch('gateway.dangkythi_views.call_api', side_effect=self.fake(them=True)) as api:
            self.client.post('/admin/dang-ky-thi/9/them/', {'ma_sv': '2591050001', 'loai': 'CDR_TH'})
        self.assertNotIn('POST', [c.args[1] for c in api.call_args_list])
        with mock.patch('gateway.dangkythi_views.call_api', side_effect=self.fake()) as api:
            self.client.post('/admin/dang-ky-thi/9/them/', {'ma_sv': '2591 050001', 'loai': 'CDR_TH'})
        d = api.call_args.kwargs['data']
        self.assertEqual((d['ma_sv'], d['ho_ten'], d['ngay_sinh']), ('2591050001', 'Sinh Viên Demo Một', '2005-03-02'))
        self.assertTrue(api.call_args.args[2].endswith('dangkythi/dot/9/them/'))

    def test_doi_chieu_sao_ke_xem_truoc_va_xac_nhan_mot_lan(self):
        kq = {'tong': 3, 'cot': 'Theo dòng tiêu đề: Nội dung = cột F', 'giao_dich': [{'ma_giao_dich': 'FT001', 'so_tien': 300000,
              'noi_dung': 'DT00012 2591050001', 'thoi_gian': '20/12/2026'}],
              'dem': {'KHOP': 1, 'THIEU_TIEN': 0, 'DA_NOP': 0, 'TRUNG': 0, 'KHONG_KHOP': 2},
              'items': [{'ma_giao_dich': 'FT001', 'so_tien_text': '300.000 đồng', 'noi_dung': 'DT00012 2591050001',
                         'thoi_gian': '20/12/2026', 'ket_qua': 'KHOP', 'ma_dang_ky': 'DT00012', 'ho_ten': 'Sinh Viên Demo Một',
                         'ma_sv': '2591050001', 'dot': 'DEMO Đợt III', 'le_phi_text': '300.000 đồng'}]}
        tep = SimpleUploadedFile('saoke.xlsx', b'PK', content_type='application/vnd.ms-excel')
        with mock.patch('gateway.dangkythi_views.call_api', return_value=resp(200, kq)) as api:
            r = self.client.post('/admin/dang-ky-thi/sao-ke/', {'dot': '9', 'tep': tep})
        self.assertIn('file', api.call_args.kwargs['files'])
        self.assertContains(r, 'Xác nhận 1 đăng ký Đã nộp lệ phí')
        self.assertContains(r, 'Theo dòng tiêu đề')
        with mock.patch('gateway.dangkythi_views.call_api', return_value=resp(200, {'message': 'Đã xác nhận 1'})) as api:
            r = self.client.post('/admin/dang-ky-thi/sao-ke/xac-nhan/')
        self.assertEqual(api.call_args.kwargs['data']['giao_dich'][0]['ma_giao_dich'], 'FT001')
        self.assertIn('trang_thai=DA_DOI_SOAT', r['Location'])
        with mock.patch('gateway.dangkythi_views.call_api') as api:
            self.client.post('/admin/dang-ky-thi/sao-ke/xac-nhan/')           # phiên đã dùng -> không gửi lần hai
        api.assert_not_called()

    def test_xuat_file_va_quyen(self):
        ok = resp(200, content=b'PK', headers={'Content-Type': 'application/vnd.ms-excel',
                                               'Content-Disposition': 'attachment; filename="a.xlsx"'})
        with mock.patch('gateway.dangkythi_views.call_api', return_value=ok) as api:
            self.assertEqual(self.client.get('/admin/dang-ky-thi/9/xuat/?kieu=du-thi').content, b'PK')
            self.assertTrue(api.call_args.args[2].endswith('dot/9/xuat-du-thi/'))
            self.client.get('/admin/dang-ky-thi/hoan-tien/xuat/')
            self.assertEqual(api.call_args.kwargs['params'], {'trang_thai': 'CHO_HOAN_TIEN'})
        tao('cv1', 'teacher')
        self.client.logout()
        self.client.login(username='cv1', password=PW)
        self.assertEqual(self.client.get('/admin/dang-ky-thi/').status_code, 403)

    def test_dashboard_tom_tat(self):
        def fake(request, urls, ttl=60, timeout=30):
            return {u: ({'dot': [dict(DOT, dem={'DA_DANG_KY': 5, 'DA_DOI_SOAT': 7})], 'cho_hoan': 1}
                        if 'dangkythi/dot' in u else None) for u in urls}
        with mock.patch('gateway.views.parallel_api_get', side_effect=fake):
            r = self.client.get('/admin/dashboard/')
        # Thẻ "Việc cần làm": số chờ nộp, số đợt mở / đã nộp, số chờ hoàn
        self.assertContains(r, 'Việc cần làm')
        self.assertContains(r, '<span class="hd-todo-n">5</span>', html=True)
        self.assertContains(r, 'Đăng ký thi CĐR chờ nộp lệ phí')
        self.assertContains(r, '1 đợt đang mở, 7 đã nộp')
        self.assertContains(r, '<span class="hd-todo-n is-red">1</span>', html=True)
        self.assertContains(r, 'Yêu cầu hoàn lệ phí thi')


class BaoLuuCanBoTests(TestCase):
    """Lọc "Bảo lưu", tóm tắt số cần kiểm tra, nhãn đối chiếu điểm đợt cũ, điểm tối thiểu ở cấu hình đợt."""

    def setUp(self):
        tao('nv1', 'staff')
        self.client.login(username='nv1', password=PW)

    def test_loc_va_nhan_doi_chieu(self):
        goc = DangKyThiCanBoTests.fake(None)
        dc = {'ma': 'DUOI_NGUONG', 'nhan': 'Phần bảo lưu dưới điểm tối thiểu', 'tone': 'danger',
              'chi_tiet': 'Đợt II năm học 2026-2027: Trắc nghiệm 20, dưới tối thiểu 25.', 'can_kiem_tra': True}

        def fake(request, method, url, data=None, files=None, params=None):
            r = goc(request, method, url, data, files, params)
            if url.endswith('dangkythi/dot/9/'):
                j = r.json()
                j['dot'].update(nhan_bao_luu=True, nguong_bao_luu_1=25, nguong_bao_luu_2=None,
                                phan_bao_luu=[{'ma': 'TN', 'ten': 'Phần 1: Trắc nghiệm', 'thi': 'Phần 2: Thực hành'},
                                              {'ma': 'TH', 'ten': 'Phần 2: Thực hành', 'thi': 'Phần 1: Trắc nghiệm'}])
                j['bao_luu'] = {'tong': 3, 'can_kiem_tra': 1}
                j['rows'][0].update(bao_luu=True, hinh_thuc='BAO_LUU', phan_bao_luu_label='Phần 1: Trắc nghiệm',
                                    phan_du_thi='Phần 2: Thực hành', dot_bao_luu='Đợt II năm học 2026-2027', doi_chieu=dc)
            return r
        with mock.patch('gateway.dangkythi_views.call_api', side_effect=fake) as api:
            r = self.client.get('/admin/dang-ky-thi/?dot=9&hinh_thuc=CAN_KIEM_TRA&trang_thai=ALL')
        self.assertEqual(api.call_args_list[-1].kwargs['params']['hinh_thuc'], 'CAN_KIEM_TRA')
        self.assertContains(r, '<option value="CAN_KIEM_TRA" selected>Bảo lưu cần kiểm tra</option>', html=False)
        self.assertContains(r, '1 cần kiểm tra điểm đợt cũ')
        self.assertContains(r, '<span class="badge-status badge-danger">Phần bảo lưu dưới điểm tối thiểu</span>', html=False)
        self.assertContains(r, 'name="nguong_bao_luu_1" class="form-control" inputmode="decimal" value="25"', html=False)
        self.assertContains(r, 'Điểm tối thiểu để bảo lưu Phần 2: Thực hành')
        with mock.patch('gateway.dangkythi_views.call_api', return_value=resp(200, {'message': 'OK'})) as api:
            self.client.post('/admin/dang-ky-thi/9/cau-hinh/', {'nguong_bao_luu_1': '25', 'nguong_bao_luu_2': ''})
        self.assertEqual((api.call_args.kwargs['data']['nguong_bao_luu_1'], api.call_args.kwargs['data']['nguong_bao_luu_2']),
                         ('25', ''))


class BaoLuuSinhVienTests(TestCase):
    def setUp(self):
        tao('2591050001', 'student')
        self.client.login(username='2591050001', password=PW)

    def test_goi_y_ket_qua_cu_tren_form(self):
        kq = [{'ten_dot': 'Đợt II năm học 2026-2027', 'ngay_thi': '14/11/2026', 'tong': '42', 'dat': False, 'vang': False,
               'phan': [{'ten': 'Phần 1: Trắc nghiệm', 'diem': '30'}, {'ten': 'Phần 2: Thực hành', 'diem': '12'}]}]
        tq = resp(200, {'dot_mo': [dict(DOT, ket_qua_cu=kq)], 'dang_ky': [], 'tai_khoan': TK})
        with mock.patch('gateway.boiduong_views._cached_get_json',
                        side_effect=DangKyThiSinhVienTests._cached(None)), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=tq) as g:
            r = self.client.get('/dang-ky-thi-cdr/')
        self.assertEqual(g.call_args.kwargs['params'], {'sinh_vien_id': 5})
        self.assertContains(r, 'Kết quả của bạn trong 24 tháng')
        self.assertContains(r, 'Đợt II năm học 2026-2027 (14/11/2026): Phần 1: Trắc nghiệm <b>30</b> · Phần 2: Thực hành <b>12</b> – tổng 42',
                            html=False)
        tq = resp(200, {'dot_mo': [dict(DOT, ket_qua_cu=[])], 'dang_ky': [], 'tai_khoan': TK})
        with mock.patch('gateway.boiduong_views._cached_get_json',
                        side_effect=DangKyThiSinhVienTests._cached(None)), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=tq):
            r = self.client.get('/dang-ky-thi-cdr/')
        self.assertContains(r, 'Phần mềm chưa có điểm của bạn trong 24 tháng gần đây')
