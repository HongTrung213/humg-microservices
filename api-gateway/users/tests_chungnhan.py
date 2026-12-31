"""Kiểm thử giao diện đăng ký nhận chứng nhận Tin học, Ngoại ngữ trên Gateway (Cổng sinh viên + trang cán bộ).
Dữ liệu ở certificate-service / student-service được giả lập.  Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users"""
from unittest import mock

from django.test import TestCase

from users.tests_dangky import PW, resp, tao

CH = {'mo_dang_ky': True, 'huong_dan': 'Đăng ký từ ngày 1 đến hết tháng, nhận tuần đầu tháng sau.', 'link_uy_quyen':
      'https://cfi.example.edu.vn/mau-uy-quyen', 'ky_hien_tai': '2026-12', 'ky_hien_tai_label': '12/2026',
      'du_kien_nhan': 'tuần đầu tháng 01/2027', 'nguoi_cap_nhat': '', 'cap_nhat_luc': ''}
DK = {'id': 3, 'ma_dang_ky': 'CN00003', 'loai': 'TIN_HOC', 'loai_label': 'Tin học', 'ma_sv': '2591050001',
      'ho_ten': 'Sinh Viên Demo Một', 'ngay_sinh_text': '02/03/2005', 'lop': 'DCCTKT70', 'khoa': 'K70', 'sdt': '0900000000',
      'ky': '2026-12', 'ky_label': '12/2026', 'du_kien_nhan': 'tuần đầu tháng 01/2027', 'can_cu': 'Kỳ kiểm tra Đợt III (72 điểm)',
      'ghi_chu': '', 'trang_thai': 'CHO_XU_LY', 'trang_thai_label': 'Chờ xử lý', 'ly_do': '', 'nguoi_nhan_ho': '',
      'nguoi_tao': '', 'nguoi_xu_ly': '', 'ngay_dang_ky_text': '20/12/2026 08:00', 'ngay_cap_nhat_text': '',
      'ngay_nhan_text': '', 'huy_duoc': True}
SV = [{'id': 5, 'ma_sv': '2591050001', 'ho_ten': 'Sinh Viên Demo Một', 'ngay_sinh': '2005-03-02', 'lop': 'DCCTKT70',
       'khoa_hoc': 'K70', 'so_dien_thoai': '0900000000', 'email_truong': 'demo1@example.edu.vn'}]


def cdr(th='DAT', nn='CHUA_DAT'):
    return {'trang_thai_th': th, 'trang_thai_th_label': {'DAT': 'Đạt', 'MIEN': 'Miễn'}.get(th, 'Chưa đạt'),
            'nguon_th': 'Kỳ kiểm tra Đợt III (72 điểm)' if th == 'DAT' else '', 'trang_thai_nn': nn,
            'trang_thai_nn_label': {'DAT': 'Đạt', 'MIEN': 'Miễn'}.get(nn, 'Chưa đạt'),
            'nguon_nn': 'Chứng chỉ VSTEP B1' if nn == 'DAT' else '', 'check_dat_tin_hoc': th == 'DAT',
            'check_dat_ngoai_ngu': nn == 'DAT'}


class ChungNhanSinhVienTests(TestCase):
    def setUp(self):
        tao('2591050001', 'student')
        self.client.login(username='2591050001', password=PW)

    def _cached(self, **kw):
        def f(url, ttl=60, timeout=8):
            return cdr(**kw) if 'cdr-status' in url else SV
        return f

    def test_hien_form_chi_cho_loai_da_dat(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.chungnhan_views.requests.get', return_value=resp(200, {'cau_hinh': CH, 'dang_ky': []})) as g:
            r = self.client.get('/dang-ky-chung-nhan/')
        self.assertIn('/chungnhan/sv/2591050001/', g.call_args.args[0])
        self.assertContains(r, 'Căn cứ: Kỳ kiểm tra Đợt III (72 điểm)')
        self.assertContains(r, 'name="loai" value="TIN_HOC"')
        self.assertNotContains(r, 'name="loai" value="NGOAI_NGU"')
        self.assertContains(r, 'Hệ thống chưa ghi nhận bạn đạt CĐR Ngoại ngữ')
        self.assertContains(r, 'tuần đầu tháng 01/2027')
        self.assertContains(r, 'Tải mẫu giấy ủy quyền')
        self.assertContains(r, 'value="0900000000"')

    def test_dang_ky_lay_ho_so_tu_tai_khoan_va_can_cu(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached(nn='DAT')), \
                mock.patch('gateway.chungnhan_views.requests.post', return_value=resp(201, {'message': 'Đã ghi nhận'})) as p:
            r = self.client.post('/dang-ky-chung-nhan/', {'loai': ['TIN_HOC', 'NGOAI_NGU', 'XYZ'], 'sdt': '0900000000',
                                                          'ho_ten': 'Người Khác', 'ma_sv': '9999999999'})
        self.assertIn('/chungnhan/sv/2591050001/dang-ky/', p.call_args.args[0])
        data = p.call_args.kwargs['json']
        self.assertEqual(data['loai'], ['TIN_HOC', 'NGOAI_NGU'])
        self.assertEqual((data['ho_ten'], data['ngay_sinh'], data['sinh_vien_id']), ('Sinh Viên Demo Một', '2005-03-02', 5))
        self.assertEqual(data['can_cu_NGOAI_NGU'], 'Chứng chỉ VSTEP B1')
        self.assertEqual(r['Location'], '/dang-ky-chung-nhan/')

    def test_chua_dat_hoac_mien_thi_khong_gui(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached(th='MIEN')), \
                mock.patch('gateway.chungnhan_views.requests.post') as p:
            self.client.post('/dang-ky-chung-nhan/', {'loai': 'TIN_HOC', 'sdt': '0900000000'})
            self.client.post('/dang-ky-chung-nhan/', {'loai': 'NGOAI_NGU', 'sdt': '0900000000'})
        p.assert_not_called()

    def test_hien_trang_thai_va_huy(self):
        da_co = dict(DK, id=4, ma_dang_ky='CN00004', loai='NGOAI_NGU', loai_label='Ngoại ngữ', trang_thai='DA_CO',
                     trang_thai_label='Đã có – mời nhận', huy_duoc=False)
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached(nn='DAT')), \
                mock.patch('gateway.chungnhan_views.requests.get',
                           return_value=resp(200, {'cau_hinh': CH, 'dang_ky': [DK, da_co]})):
            r = self.client.get('/dang-ky-chung-nhan/')
        self.assertContains(r, 'CN00003')
        self.assertContains(r, 'Chứng nhận đã có.')
        self.assertContains(r, '>Hủy đăng ký</button>', count=1)
        self.assertNotContains(r, 'id="cn-form"')                       # cả hai loại đã đăng ký -> không còn form
        with mock.patch('gateway.chungnhan_views.requests.post', return_value=resp(200, {'message': 'Đã hủy'})) as p:
            self.client.post('/dang-ky-chung-nhan/3/huy/')
        self.assertIn('/chungnhan/sv/2591050001/huy/3/', p.call_args.args[0])

    def test_dong_dang_ky_va_can_bo_bi_chuyen_huong(self):
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=self._cached()), \
                mock.patch('gateway.chungnhan_views.requests.get',
                           return_value=resp(200, {'cau_hinh': dict(CH, mo_dang_ky=False), 'dang_ky': []})):
            r = self.client.get('/dang-ky-chung-nhan/')
        self.assertContains(r, 'tạm dừng nhận đăng ký')
        self.assertNotContains(r, '>Đăng ký</button>')
        tao('nv3', 'staff')
        self.client.logout()
        self.client.login(username='nv3', password=PW)
        self.assertEqual(self.client.get('/dang-ky-chung-nhan/')['Location'], '/admin/dang-ky-chung-nhan/')


class ChungNhanCanBoTests(TestCase):
    def setUp(self):
        tao('nv1', 'staff')
        self.client.login(username='nv1', password=PW)

    def _ds(self, rows=None):
        return {'cau_hinh': CH, 'dem': {'CHO_XU_LY': 1, 'ALL': 1}, 'tong': 1, 'rows': rows or [DK],
                'cac_ky': [{'ky': '2026-12', 'label': '12/2026', 'n': 1, 'cho': 1}]}

    def test_danh_sach_loc_theo_thang(self):
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, self._ds())) as api:
            r = self.client.get('/admin/dang-ky-chung-nhan/?ky=2026-12&loai=TIN_HOC&q=2591')
        self.assertEqual(api.call_args.kwargs['params'], {'ky': '2026-12', 'loai': 'TIN_HOC', 'trang_thai': 'CHO_XU_LY',
                                                          'q': '2591'})
        self.assertContains(r, 'CN00003')
        self.assertContains(r, 'Kỳ kiểm tra Đợt III (72 điểm)')
        self.assertContains(r, 'Tháng 12/2026: 1 chờ xử lý')
        self.assertContains(r, 'ky=2026-12&amp;loai=TIN_HOC&amp;trang_thai=CHO_XU_LY&amp;q=2591')   # nút xuất giữ bộ lọc
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, self._ds())) as api:
            self.client.get('/admin/dang-ky-chung-nhan/?trang_thai=ALL')
        self.assertEqual(api.call_args.kwargs['params']['trang_thai'], '')

    def test_doi_trang_thai_theo_dong_va_ca_bo_loc(self):
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, {'message': 'Đã chuyển 1'})) as api:
            r = self.client.post('/admin/dang-ky-chung-nhan/trang-thai/', {
                'ids': ['3', 'x'], 'trang_thai': 'DA_NHAN', 'nguoi_nhan_ho': 'Nguyễn Văn A', '_ky': '2026-12',
                '_trang_thai': 'DA_CO'})
        self.assertEqual(api.call_args.kwargs['data']['ids'], '3')
        self.assertEqual(api.call_args.kwargs['data']['nguoi_nhan_ho'], 'Nguyễn Văn A')
        self.assertIn('ky=2026-12', r['Location'])
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, {'message': 'Đã chuyển 9'})) as api:
            self.client.post('/admin/dang-ky-chung-nhan/trang-thai/', {
                'tat_ca': '1', 'trang_thai': 'DANG_LAM', '_ky': '2026-12', '_trang_thai': 'CHO_XU_LY'})
        d = api.call_args.kwargs['data']
        self.assertEqual((d['tat_ca'], d['ky'], d['trang_thai_loc']), ('1', '2026-12', 'CHO_XU_LY'))
        self.assertNotIn('ids', d)

    def test_nhap_ho_kiem_tra_dat_cdr(self):
        def fake(chua_dat):
            def f(request, method, url, data=None, files=None, params=None):
                if url.endswith('sinhvien/'):
                    return resp(200, SV)
                if url.endswith('cdr-status/'):
                    return resp(200, cdr(th='CHUA_DAT' if chua_dat else 'DAT'))
                return resp(201, {'message': 'Đã thêm'})
            return f
        with mock.patch('gateway.chungnhan_views.call_api', side_effect=fake(True)) as api:
            self.client.post('/admin/dang-ky-chung-nhan/them/', {'ma_sv': '2591050001', 'loai': 'TIN_HOC'})
        self.assertNotIn('POST', [c.args[1] for c in api.call_args_list])
        with mock.patch('gateway.chungnhan_views.call_api', side_effect=fake(True)) as api:
            self.client.post('/admin/dang-ky-chung-nhan/them/', {'ma_sv': '2591050001', 'loai': 'TIN_HOC',
                                                                 'bo_qua_kiem_tra': 'on'})
        self.assertIn('Cán bộ kiểm tra minh chứng', api.call_args.kwargs['data']['can_cu_TIN_HOC'])
        with mock.patch('gateway.chungnhan_views.call_api', side_effect=fake(False)) as api:
            r = self.client.post('/admin/dang-ky-chung-nhan/them/', {'ma_sv': '2591 050001', 'loai': 'TIN_HOC', 'ho_ten': 'Sai'})
        d = api.call_args.kwargs['data']
        self.assertEqual((d['ma_sv'], d['ho_ten'], d['ngay_sinh'], d['loai']),
                         ('2591050001', 'Sinh Viên Demo Một', '2005-03-02', 'TIN_HOC'))
        self.assertEqual(d['can_cu_TIN_HOC'], 'Kỳ kiểm tra Đợt III (72 điểm)')
        self.assertIn('q=2591050001', r['Location'])

    def test_xuat_va_quyen(self):
        with mock.patch('gateway.chungnhan_views.call_api',
                        return_value=resp(200, content=b'PK', headers={'Content-Type': 'application/vnd.ms-excel',
                                                                        'Content-Disposition': 'attachment; filename="a.xlsx"'})):
            r = self.client.get('/admin/dang-ky-chung-nhan/xuat/?ky=2026-12')
        self.assertEqual(r.content, b'PK')
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, self._ds())):
            r = self.client.get('/admin/dang-ky-chung-nhan/?trang_thai=ALL&q=Nguyễn Văn')
        self.assertContains(r, 'xuat/?trang_thai=ALL&amp;q=Nguy%E1%BB%85n+V%C4%83n"')   # xuất đúng bộ lọc "Tất cả"
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, content=b'PK')) as api:
            self.client.get('/admin/dang-ky-chung-nhan/xuat/?trang_thai=ALL')
        self.assertEqual(api.call_args.kwargs['params']['trang_thai'], '')
        tao('cv1', 'teacher')
        self.client.logout()
        self.client.login(username='cv1', password=PW)
        self.assertEqual(self.client.get('/admin/dang-ky-chung-nhan/').status_code, 403)

    def test_dashboard_bao_so_cho_xu_ly(self):
        def fake(request, urls, ttl=60, timeout=30):
            return {u: ({'cho_xu_ly': 4, 'dang_lam': 2, 'da_co': 1} if 'chungnhan/dem' in u else None) for u in urls}
        with mock.patch('gateway.views.parallel_api_get', side_effect=fake):
            r = self.client.get('/admin/dashboard/')
        self.assertContains(r, '<span class="hd-todo-n">4</span>', html=True)
        self.assertContains(r, 'Đăng ký nhận chứng nhận chờ xử lý')
        self.assertContains(r, '2 đang làm · 1 đã có, chưa đến nhận')
