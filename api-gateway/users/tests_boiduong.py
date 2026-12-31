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
      'hinh_thuc': [{'value': 'OFFLINE', 'label': 'Trực tiếp'}, {'value': 'ONLINE', 'label': 'Trực tuyến'}]}
CB = {'loai': 'CDR_TH', 'loai_label': 'CĐR Tin học', 'si_so_toi_thieu': 2, 'tong': 3, 'da_doi_soat': 1, 'chua_doi_soat': 2,
      'du': True, 'mo_dang_ky': True,
      'hinh_thuc': [{'value': 'OFFLINE', 'label': 'Trực tiếp', 'tong': 3, 'da_doi_soat': 1, 'du': True}]}
DK = {'id': 3, 'ma_dang_ky': 'TH00003', 'loai': 'CDR_TH', 'loai_label': 'CĐR Tin học', 'ma_sv': '2591050001',
      'ho_ten': 'Sinh Viên Demo Một', 'lop': 'DCCTKT70', 'khoa': 'K70', 'sdt': '0900000000', 'email': '', 'hinh_thuc': 'OFFLINE',
      'hinh_thuc_label': 'Trực tiếp', 'ghi_chu': '', 'trang_thai': 'DA_DANG_KY', 'trang_thai_label': 'Đã đăng ký',
      'ngay_dang_ky': '2026-12-20T08:00:00+07:00', 'ngay_doi_soat': None, 'nguoi_doi_soat': '', 'ly_do': '', 'dot_id': None,
      'dot_ten': '', 'dot_status': '', 'nhom': None}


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
                'rows': rows if rows is not None else [DK], 'trang_thai': 'CHO_XEP', 'canh_bao': CB}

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

    def test_can_bo_khong_vao_trang_sinh_vien(self):
        tao('nv3', 'staff')
        self.client.logout()
        self.client.login(username='nv3', password=PW)
        r = self.client.get('/dang-ky-lop-boi-duong/')
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/')
