"""Kiểm thử giao diện V15 (hình thức học, sửa nhóm, thêm / gỡ sinh viên) và đăng ký lớp bồi dưỡng CĐR trên Gateway.
Dữ liệu ở training-service / student-service được giả lập.  Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users"""
import io
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from users.tests_dangky import DOT, NHOM, PW, TUAN, resp, tao

DOT_CDR = dict(DOT, id=7, name='Phân lớp CĐR Tin học 12/2026', status='DRAFT', status_label='Nháp', mode_based=True,
               loai='CDR_TH', loai_label='CĐR Tin học', phan_lop_xong=False)
NHOM_V15 = [dict(NHOM[0], id=21, group_code='01', learning_mode='OFFLINE', learning_mode_label='Trực tiếp', active=True,
                 is_full=True, registered=28, capacity=28),
            dict(NHOM[1], id=22, group_code='02', learning_mode='ONLINE', learning_mode_label='Trực tuyến', active=False,
                 is_full=False, registered=0, capacity=40, is_over_plan=False, over_plan_count=0, remaining=40)]
SV_V15 = [{'id': 31, 'student_code': '2591050001', 'full_name': 'Sinh Viên Demo Một', 'date_of_birth': None, 'gender': '',
           'administrative_class': 'DCCTKT70', 'hl': '', 'note': '', 'group_id': None, 'group_code': None, 'phone': '0900000000',
           'learning_mode': 'OFFLINE', 'learning_mode_label': 'Trực tiếp', 'cohort': 'K70', 'tuition': 'Đã nộp',
           'deferral': '', 'dang_ky_id': 3},
          {'id': 32, 'student_code': '2591050002', 'full_name': 'Sinh Viên Demo Hai', 'date_of_birth': None, 'gender': '',
           'administrative_class': '', 'hl': '', 'note': '', 'group_id': None, 'group_code': None, 'phone': '',
           'learning_mode': 'ONLINE', 'learning_mode_label': 'Trực tuyến', 'cohort': '', 'tuition': '', 'deferral': '',
           'dang_ky_id': None}]
CHI_TIET_V15 = {'campaign': DOT_CDR, 'editable': True, 'is_open': False, 'groups': NHOM_V15, 'week': TUAN,
                'students': SV_V15, 'modes': [{'mode': 'OFFLINE', 'label': 'Trực tiếp', 'groups': 1, 'total': 1, 'registered': 0,
                                               'waiting': 1, 'free': 0, 'shortage': 1, 'missing_phone': 0}],
                'stats': {'student_total': 2, 'registered_total': 0, 'unregistered_total': 2, 'total_capacity': 68,
                          'capacity_warning': 0, 'group_total': 2, 'percent': 0}}
CH = {'loai': 'CDR_TH', 'loai_label': 'CĐR Tin học', 'mo_dang_ky': True, 'hoc_phi': 1500000, 'hoc_phi_text': '1.500.000 đồng',
      'huong_dan_nop_tien': 'Chuyển khoản theo hướng dẫn của Trung tâm.', 'si_so_toi_thieu': 2, 'si_so_toi_da': 40,
      'ten_mon': 'Lớp bồi dưỡng CĐR Tin học', 'cho_truc_tiep': True, 'cho_truc_tuyen': True,
      'hinh_thuc': [{'value': 'OFFLINE', 'label': 'Trực tiếp'}, {'value': 'ONLINE', 'label': 'Trực tuyến'}],
      'mau_noi_dung': '{MSSV}.{HOTEN}.{SDT}.CNTTplus01', 'mau_vi_du': '2621010001.Nguyen Van A.0907654321.CNTTplus01',
      'tu_mau': [{'ma': '{MSSV}', 'ten': 'MSSV'}], 'cac_dot_bao_luu': [], 'cac_dot_bao_luu_text': ''}
CH_TATC = dict(CH, loai='TATCPLUS', loai_label='TATCPlus', ten_mon='Tiếng Anh tăng cường TATCPlus', hoc_phi=1635300,
               hoc_phi_text='1.635.300 đồng', mau_noi_dung='{MSSV} {HOTENLIEN} {SDT} TATCPlus {KHOA}',
               mau_vi_du='2621010001 NguyenVanA 0907654321 TATCPlus K71',
               cac_dot_bao_luu=['Đợt 3 năm 2026 (Tháng 9, 10 năm 2026)', 'Đợt 4 năm 2026 (Tháng 10, 11 năm 2026)'])
TK = {'ngan_hang_bin': '970418', 'ngan_hang': 'BIDV', 'so_tai_khoan': '1234567891', 'ten_tai_khoan': 'TRUNG TAM (DEMO)',
      'du': True, 'nguoi_cap_nhat': '', 'cac_ngan_hang': [{'bin': '970418', 'ten': 'BIDV'}]}
CB = {'loai': 'CDR_TH', 'loai_label': 'CĐR Tin học', 'si_so_toi_thieu': 2, 'tong': 3, 'da_doi_soat': 1, 'chua_doi_soat': 2,
      'du': True, 'mo_dang_ky': True,
      'hinh_thuc': [{'value': 'OFFLINE', 'label': 'Trực tiếp', 'tong': 3, 'da_doi_soat': 1, 'du': True}]}
DK = {'id': 3, 'ma_dang_ky': 'TH00003', 'loai': 'CDR_TH', 'loai_label': 'CĐR Tin học', 'ma_sv': '2591050001',
      'ho_ten': 'Sinh Viên Demo Một', 'lop': 'DCCTKT70', 'khoa': 'K70', 'sdt': '0900000000', 'email': '', 'hinh_thuc': 'OFFLINE',
      'hinh_thuc_label': 'Trực tiếp', 'ghi_chu': '', 'trang_thai': 'DA_DANG_KY', 'trang_thai_label': 'Đã đăng ký',
      'ngay_dang_ky': '2026-12-20T08:00:00+07:00', 'ngay_doi_soat': None, 'nguoi_doi_soat': '', 'ly_do': '', 'dot_id': None,
      'dot_ten': '', 'dot_status': '', 'nhom': None, 'bao_luu_tu': '', 'phai_nop': 1500000,
      'phai_nop_text': '1.500.000 đồng', 'noi_dung_ck': '2591050001.Sinh Vien Demo Mot.0900000000.CNTTplus01',
      'so_tien_da_nop': None, 'so_tien_da_nop_text': '', 'ma_giao_dich': '', 'qr': ''}
QR = ('00020101021238540010A00000072701240006970418011012345678910208QRIBFTTA530370454071500000'
      '5802VN62550851' + DK['noi_dung_ck'] + '63040000')


class QuanTriV15Tests(TestCase):
    def setUp(self):
        tao('nv1', 'staff')
        self.client.login(username='nv1', password=PW)

    def test_chi_tiet_dot_v15_hien_hinh_thuc_loc_va_nut_ket_thuc(self):
        d = dict(CHI_TIET_V15, campaign=dict(DOT_CDR, status='CLOSED', status_label='Đã đóng'))
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(200, d)):
            r = self.client.get('/admin/dang-ky-lop/7/?status=missing')
        self.assertContains(r, 'Theo hình thức học')
        self.assertContains(r, 'Thiếu SĐT')
        self.assertContains(r, 'Sinh Viên Demo Hai')                    # thiếu SĐT
        self.assertNotContains(r, 'Sinh Viên Demo Một')                 # có SĐT -> bị lọc
        self.assertContains(r, 'Kết thúc phân lớp')
        self.assertContains(r, 'Dự phòng')
        self.assertContains(r, 'Đã đầy')

    def test_loc_hinh_thuc_va_phan_trang(self):
        nhieu = [dict(SV_V15[0], id=100 + i, student_code=f'25910{i:05d}', full_name=f'Demo {i:03d}') for i in range(30)]
        d = dict(CHI_TIET_V15, students=nhieu + [SV_V15[1]])
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(200, d)):
            r = self.client.get('/admin/dang-ky-lop/7/?mode=OFFLINE&size=10&page=2')
        self.assertContains(r, 'Demo 010')
        self.assertNotContains(r, 'Demo 000<')
        self.assertNotContains(r, 'Sinh Viên Demo Hai')
        self.assertContains(r, '11–20 / 30 sinh viên')

    def test_sua_nhom_tra_json_va_chuyen_tham_so(self):
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(200, {'message': 'Đã lưu nhóm 01.', 'id': 21})) as api:
            r = self.client.post('/admin/dang-ky-lop/7/nhom/21/editor/', {
                'action': 'edit', 'version': 'abc', 'group_code': '01', 'capacity': '30', 'active': '1',
                'learning_mode': 'OFFLINE', 'lessons': '[]', 'la_gi': 'x'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['id'], 21)
        method, url = api.call_args.args[1], api.call_args.args[2]
        self.assertEqual(method, 'POST')
        self.assertTrue(url.endswith('dangky/dot/7/nhom/21/editor/'))
        self.assertNotIn('la_gi', api.call_args.kwargs['data'])
        with mock.patch('gateway.dangky_views.call_api',
                        return_value=resp(409, {'detail': 'Trùng lịch', 'confirm_schedule': True})):
            r = self.client.post('/admin/dang-ky-lop/7/nhom-moi/', {'action': 'create', 'group_code': '03'})
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.json()['confirm_schedule'])

    def test_go_nhom_can_xac_nhan_va_giu_bo_loc(self):
        with mock.patch('gateway.dangky_views.call_api') as api:
            r = self.client.post('/admin/dang-ky-lop/7/sinh-vien/31/go-nhom/', {'group_id': '21'})
        api.assert_not_called()
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(200, {'message': 'Đã gỡ'})) as api:
            r = self.client.post('/admin/dang-ky-lop/7/sinh-vien/31/go-nhom/',
                                 {'group_id': '21', 'confirm': 'yes', '_status': 'registered', '_page': '2',
                                  '_khac': 'https://evil.example'})
        self.assertTrue(api.call_args.args[2].endswith('dot/7/sinh-vien/31/go-nhom/'))
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/7/?status=registered&page=2#sinh-vien')

    def test_them_sinh_vien_thu_cong(self):
        with mock.patch('gateway.dangky_views.call_api',
                        return_value=resp(201, {'message': 'Đã thêm', 'student_code': '2591050009'})) as api:
            r = self.client.post('/admin/dang-ky-lop/7/sinh-vien/them/', {
                'student_code': '2591050009', 'full_name': 'Demo Chín', 'learning_mode': 'ONLINE', 'phone': ''})
        self.assertEqual(api.call_args.kwargs['data']['learning_mode'], 'ONLINE')
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/7/?q=2591050009#sinh-vien')

    def test_ket_thuc_phan_lop(self):
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(200, {'message': 'Đã kết thúc phân lớp'})) as api:
            r = self.client.post('/admin/dang-ky-lop/7/ket-thuc-phan-lop/')
        self.assertTrue(api.call_args.args[2].endswith('dot/7/ket-thuc-phan-lop/'))
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/7/')


class BoiDuongQuanTriTests(TestCase):
    def setUp(self):
        tao('nv2', 'staff')
        self.client.login(username='nv2', password=PW)

    def _ds(self, rows=None):
        return {'cau_hinh': CH, 'dem': {'CHO_XEP': 3, 'DA_DANG_KY': 2, 'DA_DOI_SOAT': 1, 'DANG_PHAN_LOP': 0},
                'rows': rows if rows is not None else [DK], 'trang_thai': 'CHO_XEP', 'canh_bao': CB, 'tai_khoan': TK}

    def test_phan_quyen(self):
        tao('gv', 'teacher')
        self.client.logout()
        self.client.login(username='gv', password=PW)
        self.assertEqual(self.client.get('/admin/lop-boi-duong-cdr/').status_code, 403)

    def test_danh_sach_hien_canh_bao_va_dem(self):
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, self._ds())) as api:
            r = self.client.get('/admin/lop-boi-duong-cdr/?loai=CDR_TH&trang_thai=CHO_XEP')
        self.assertEqual(api.call_args.kwargs['params']['loai'], 'CDR_TH')
        self.assertContains(r, 'TH00003')
        self.assertContains(r, 'Đã đủ sĩ số tối thiểu để mở lớp')
        self.assertContains(r, 'name="ids" value="3"')
        self.assertContains(r, '1.500.000 đồng')

    def test_doi_trang_thai_hang_loat(self):
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, {'message': 'Đã chuyển 1 đăng ký'})) as api:
            r = self.client.post('/admin/lop-boi-duong-cdr/trang-thai/', {
                'loai': 'CDR_TH', 'ids': ['3', 'x'], 'trang_thai': 'DA_DOI_SOAT', '_trang_thai': 'CHO_XEP'})
        self.assertEqual(api.call_args.kwargs['data']['ids'], [3])
        self.assertEqual(r['Location'], '/admin/lop-boi-duong-cdr/?loai=CDR_TH&trang_thai=CHO_XEP')

    def test_doi_soat_xem_truoc_roi_xac_nhan_bang_id_trong_phien(self):
        kq = {'items': [{'dong': 4, 'ma_dang_ky': 'TH00003', 'ma_sv': '2591050001', 'ho_ten': 'Sinh Viên Demo Một',
                         'trang_thai': 'Đã đăng ký', 'ket_qua': 'se_doi_soat', 'id': 3}],
              'dem': {'se_doi_soat': 1, 'da_doi_soat': 0, 'khong_hop_le': 0, 'khong_tim_thay': 0}, 'ids': [3], 'bo_trong': 2}
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, kq)) as api:
            r = self.client.post('/admin/lop-boi-duong-cdr/doi-soat/', {
                'loai': 'CDR_TH', 'tep': SimpleUploadedFile('doi_soat.xlsx', b'PK\x03\x04x')})
        self.assertIn('file', api.call_args.kwargs['files'])
        self.assertContains(r, 'Xác nhận 1 đăng ký Đã đối soát')
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, {'message': 'Đã chuyển 1'})) as api:
            r = self.client.post('/admin/lop-boi-duong-cdr/doi-soat/xac-nhan/', {'loai': 'CDR_TH', 'ids': '99'})
        self.assertEqual(api.call_args.kwargs['data'], {'ids': [3], 'trang_thai': 'DA_DOI_SOAT'})
        with mock.patch('gateway.boiduong_views.call_api') as api:         # phiên đã dùng -> không xác nhận lần hai
            self.client.post('/admin/lop-boi-duong-cdr/doi-soat/xac-nhan/', {'loai': 'CDR_TH'})
        api.assert_not_called()

    def test_tao_dot_phan_lop_chuyen_sang_chi_tiet_dot(self):
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(201, {'id': 7, 'message': 'Đã tạo'})) as api:
            r = self.client.post('/admin/lop-boi-duong-cdr/phan-lop/', {'loai': 'CDR_TH', 'hinh_thuc': ['OFFLINE', 'XYZ']})
        self.assertEqual(api.call_args.kwargs['data']['hinh_thuc'], ['OFFLINE'])
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/7/')

    def test_nhap_ho_lay_ho_so_va_chan_sv_da_dat(self):
        def fake(request, method, url, data=None, files=None, params=None):
            if url.endswith('sinhvien/'):
                return resp(200, [{'id': 5, 'ma_sv': '2591050001', 'ho_ten': 'Sinh Viên Demo Một', 'lop': 'DCCTKT70',
                                   'khoa_hoc': 'K70', 'so_dien_thoai': ''}])
            if url.endswith('cdr-status/'):
                return resp(200, {'check_dat_tin_hoc': False})
            return resp(201, {'message': 'Đã thêm đăng ký TH00004'})
        with mock.patch('gateway.boiduong_views.call_api', side_effect=fake) as api:
            r = self.client.post('/admin/lop-boi-duong-cdr/them/', {'loai': 'CDR_TH', 'ma_sv': '2591 050001',
                                                                    'hinh_thuc': 'OFFLINE', 'ho_ten': 'Sai'})
        data = api.call_args.kwargs['data']
        self.assertEqual((data['ma_sv'], data['ho_ten'], data['khoa']), ('2591050001', 'Sinh Viên Demo Một', 'K70'))
        self.assertIn('q=2591050001', r['Location'])

        def dat(request, method, url, data=None, files=None, params=None):
            if url.endswith('cdr-status/'):
                return resp(200, {'check_dat_tin_hoc': True})
            return fake(request, method, url, data, files, params)
        with mock.patch('gateway.boiduong_views.call_api', side_effect=dat) as api:
            self.client.post('/admin/lop-boi-duong-cdr/them/', {'loai': 'CDR_TH', 'ma_sv': '2591050001', 'hinh_thuc': 'OFFLINE'})
        self.assertNotIn('POST', [c.args[1] for c in api.call_args_list])

    def test_tab_tatcplus_tai_khoan_cu_phap_va_sao_ke(self):
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, self._ds())) as api:
            r = self.client.get('/admin/lop-boi-duong-cdr/?loai=TATCPLUS')
        self.assertEqual(api.call_args.kwargs['params']['loai'], 'TATCPLUS')
        self.assertContains(r, 'Lớp TATCPlus')
        self.assertContains(r, '<code>2621010001.Nguyen Van A.0907654321.CNTTplus01</code>', html=False)
        self.assertContains(r, 'BIDV 1234567891')
        self.assertContains(r, 'name="mau_noi_dung"')
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, {'message': 'Đã lưu'})) as api:
            self.client.post('/admin/lop-boi-duong-cdr/tai-khoan/', {'loai': 'TATCPLUS', 'ngan_hang_bin': '970418',
                                                                     'so_tai_khoan': '2153088587', 'ten_tai_khoan': 'x'})
            self.assertEqual((api.call_args.args[1], api.call_args.kwargs['data']['so_tai_khoan']), ('PATCH', '2153088587'))
            self.client.post('/admin/lop-boi-duong-cdr/cau-hinh/TATCPLUS/', {'hoc_phi': '1635300', 'cho_truc_tiep': '1',
                                                                             'mau_noi_dung': '{MSSV} TATCPlus',
                                                                             'cac_dot_bao_luu': 'Đợt 3'})
            d = api.call_args.kwargs['data']
            self.assertTrue(api.call_args.args[2].endswith('cau-hinh/TATCPLUS/'))
            self.assertEqual((d['mau_noi_dung'], d['cac_dot_bao_luu']), ('{MSSV} TATCPlus', 'Đợt 3'))
        kq = {'dem': {'KHOP': 1, 'THIEU_TIEN': 0, 'DA_NOP': 0, 'TRUNG': 0, 'KHONG_KHOP': 3}, 'tong': 4, 'cot': 'Theo dòng',
              'items': [{'ma_giao_dich': 'FT1', 'so_tien_text': '1.635.300 đồng', 'noi_dung': '2621010001 TATCPlus',
                         'thoi_gian': '', 'ket_qua': 'KHOP', 'ma_dang_ky': 'TA00012', 'ho_ten': 'A', 'ma_sv': '2621010001',
                         'loai_label': 'TATCPlus', 'phai_nop_text': '1.635.300 đồng'}],
              'giao_dich': [{'ma_giao_dich': 'FT1', 'so_tien': 1635300, 'noi_dung': 'x', 'thoi_gian': ''}]}
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, kq)) as api:
            r = self.client.post('/admin/lop-boi-duong-cdr/sao-ke/', {
                'loai': 'TATCPLUS', 'tep': SimpleUploadedFile('sk.csv', b'Noi dung,So tien\nx,1')})
        self.assertTrue(api.call_args.args[2].endswith('bd/sao-ke/xem-truoc/'))
        self.assertContains(r, 'Xác nhận 1 đăng ký Đã đối soát')
        self.assertContains(r, 'TA00012')
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, {'message': 'Đã xác nhận 1'})) as api:
            r = self.client.post('/admin/lop-boi-duong-cdr/sao-ke/xac-nhan/')
        self.assertEqual(api.call_args.kwargs['data']['giao_dich'][0]['ma_giao_dich'], 'FT1')
        self.assertIn('loai=TATCPLUS', r['Location'])
        with mock.patch('gateway.boiduong_views.call_api') as api:          # phiên đã dùng -> không ghi lần hai
            self.client.post('/admin/lop-boi-duong-cdr/sao-ke/xac-nhan/')
        api.assert_not_called()

    def test_xuat_file(self):
        with mock.patch('gateway.boiduong_views.call_api',
                        return_value=resp(200, content=b'PK', headers={'Content-Type': 'application/vnd.ms-excel',
                                                                        'Content-Disposition': 'attachment; filename="a.xlsx"'})):
            r = self.client.get('/admin/lop-boi-duong-cdr/xuat/?loai=CDR_NN')
        self.assertEqual(r.content, b'PK')

    def test_dashboard_canh_bao(self):
        def fake(request, urls, ttl=60, timeout=30):
            return {u: ([CB] if 'bd/canh-bao' in u else None) for u in urls}
        with mock.patch('gateway.views.parallel_api_get', side_effect=fake):
            r = self.client.get('/admin/dashboard/')
        self.assertContains(r, 'Đủ sĩ số mở lớp bồi dưỡng')


class BoiDuongSinhVienTests(TestCase):
    def setUp(self):
        tao('2591050001', 'student')
        self.client.login(username='2591050001', password=PW)
        self.sv = [{'id': 5, 'ma_sv': '2591050001', 'ho_ten': 'Sinh Viên Demo Một', 'lop': 'DCCTKT70', 'khoa_hoc': 'K70',
                    'so_dien_thoai': '0900000000', 'email_truong': ''}]

    def _cached(self, dat_th=False):
        def f(url, ttl=60, timeout=8):
            if 'cdr-status' in url:
                return {'check_dat_tin_hoc': dat_th, 'check_dat_ngoai_ngu': False}
            return self.sv
        return f

    def test_trang_dang_ky_hien_form(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangky_views.requests.get', return_value=resp(200, {'cau_hinh': [CH], 'dang_ky': []})) as g:
            r = self.client.get('/dang-ky-lop-boi-duong/')
        self.assertIn('/dangky/bd/sv/2591050001/', g.call_args.args[0])
        self.assertContains(r, 'Lớp bồi dưỡng CĐR Tin học')
        self.assertContains(r, 'value="0900000000"')
        self.assertContains(r, '>Đăng ký</button>')

    def test_dang_ky_dung_mssv_va_ho_so_tu_tai_khoan(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangky_views.requests.post', return_value=resp(201, {'message': 'Đã ghi nhận'})) as p:
            r = self.client.post('/dang-ky-lop-boi-duong/', {'loai': 'CDR_TH', 'hinh_thuc': 'OFFLINE', 'sdt': '0900000000',
                                                            'ho_ten': 'Người Khác', 'ma_sv': '9999999999'})
        self.assertIn('/dangky/bd/sv/2591050001/dang-ky/', p.call_args.args[0])
        self.assertEqual(p.call_args.kwargs['json']['ho_ten'], 'Sinh Viên Demo Một')
        self.assertEqual(r['Location'], '/dang-ky-lop-boi-duong/')

    def test_da_dat_chuan_khong_dang_ky_duoc(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached(dat_th=True)), \
                mock.patch('gateway.dangky_views.requests.post') as p:
            self.client.post('/dang-ky-lop-boi-duong/', {'loai': 'CDR_TH', 'hinh_thuc': 'OFFLINE', 'sdt': '0900000000'})
        p.assert_not_called()

    def test_hien_ma_dang_ky_huong_dan_va_huy(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangky_views.requests.get', return_value=resp(200, {'cau_hinh': [CH], 'dang_ky': [DK]})):
            r = self.client.get('/dang-ky-lop-boi-duong/')
        self.assertContains(r, 'TH00003')
        self.assertContains(r, 'Chuyển khoản theo hướng dẫn của Trung tâm.')
        self.assertContains(r, 'Hủy đăng ký')
        with mock.patch('gateway.dangky_views.requests.post', return_value=resp(200, {'message': 'Đã hủy'})) as p:
            self.client.post('/dang-ky-lop-boi-duong/3/huy/')
        self.assertIn('/dangky/bd/sv/2591050001/huy/3/', p.call_args.args[0])

    def test_ma_qr_hoc_phi_va_bao_luu_tatcplus(self):
        co_qr = dict(DK, qr=QR)
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangky_views.requests.get', return_value=resp(
                    200, {'cau_hinh': [CH, CH_TATC], 'dang_ky': [co_qr], 'tai_khoan': TK})):
            r = self.client.get('/dang-ky-lop-boi-duong/')
        self.assertContains(r, 'aria-label="Mã QR nộp học phí TH00003"')
        self.assertContains(r, '<dd class="col-7 mb-1 fw-semibold">1.500.000 đồng</dd>', html=False)
        self.assertContains(r, '0900000000.CNTTplus01</code>')
        self.assertContains(r, 'chưa đủ điều kiện học tiếng Anh chính khóa')
        self.assertContains(r, '<option>Đợt 4 năm 2026 (Tháng 10, 11 năm 2026)</option>', html=False)
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangky_views.requests.post', return_value=resp(201, {'message': 'OK'})) as p:
            self.client.post('/dang-ky-lop-boi-duong/', {'loai': 'TATCPLUS', 'hinh_thuc': 'OFFLINE', 'sdt': '0900000000',
                                                        'da_nop_truoc': '1', 'bao_luu_tu': 'Đợt 3 năm 2026'})
            self.assertEqual(p.call_args.kwargs['json']['bao_luu_tu'], 'Đợt 3 năm 2026')
            self.client.post('/dang-ky-lop-boi-duong/', {'loai': 'TATCPLUS', 'hinh_thuc': 'OFFLINE', 'sdt': '0900000000',
                                                        'bao_luu_tu': 'Đợt 3 năm 2026'})        # không tick -> không gửi
            self.assertEqual(p.call_args.kwargs['json']['bao_luu_tu'], '')
        bl = dict(DK, loai='TATCPLUS', ma_dang_ky='TA00004', bao_luu_tu='Đợt 3 năm 2026', phai_nop=0, phai_nop_text='')
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.dangky_views.requests.get', return_value=resp(
                    200, {'cau_hinh': [CH, CH_TATC], 'dang_ky': [bl], 'tai_khoan': TK})):
            r = self.client.get('/dang-ky-lop-boi-duong/')
        self.assertContains(r, 'bảo lưu từ Đợt 3 năm 2026</b> nên không phải nộp học phí')

    def test_tatcplus_chan_khi_da_dat_cdr_ngoai_ngu(self):
        def f(url, ttl=60, timeout=8):
            return {'check_dat_tin_hoc': False, 'check_dat_ngoai_ngu': True} if 'cdr-status' in url else self.sv
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=f), \
                mock.patch('gateway.dangky_views.requests.post') as p:
            self.client.post('/dang-ky-lop-boi-duong/', {'loai': 'TATCPLUS', 'hinh_thuc': 'OFFLINE', 'sdt': '0900000000'})
        p.assert_not_called()

    def test_can_bo_khong_vao_trang_sinh_vien(self):
        tao('nv3', 'staff')
        self.client.logout()
        self.client.login(username='nv3', password=PW)
        r = self.client.get('/dang-ky-lop-boi-duong/')
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/')


class LocBaoLuuCanBoTests(TestCase):
    def setUp(self):
        tao('nv1', 'staff')
        self.client.login(username='nv1', password=PW)

    def test_loc_bao_luu_tu_dot_truoc(self):
        ds = {'cau_hinh': CH_TATC, 'dem': {'CHO_XEP': 3, 'BAO_LUU_TU': 2, 'BAO_LUU_CHO': 1}, 'rows': [], 'trang_thai': 'CHO_XEP',
              'canh_bao': CB, 'tai_khoan': TK}
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, ds)) as api:
            r = self.client.get('/admin/lop-boi-duong-cdr/?loai=TATCPLUS&bao_luu=1')
        self.assertEqual(api.call_args.kwargs['params']['bao_luu'], '1')
        self.assertContains(r, '<option value="1" selected>Bảo lưu từ đợt trước (2)</option>', html=False)
        self.assertContains(r, '1 chờ Trung tâm xác nhận')
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, {'message': 'OK'})):
            r = self.client.post('/admin/lop-boi-duong-cdr/trang-thai/', {'loai': 'TATCPLUS', 'ids': ['1'],
                                                                         'trang_thai': 'DA_DOI_SOAT', '_bao_luu': '1'})
        self.assertIn('bao_luu=1', r['Location'])
