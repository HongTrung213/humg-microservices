"""Cổng sinh viên: lấy lịch thi / kết quả từ kqt.cfi.humg.edu.vn, tra cứu chuyển sang kqt,
nội dung chuẩn đầu ra theo cấu hình (tiêu chí CĐR + điểm đạt).
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users.tests_kqt"""
from unittest import mock

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings

from gateway import kqt
from users.tests import make_user

PW = 'Trung#Tam2026'
KQT = dict(KQT_URL='https://kqt.cfi.humg.edu.vn', KQT_API_URL='https://kqt.example/api/cdr/v1', KQT_API_KEY='k',
           KQT_TIMEOUT=2, KQT_CACHE_GIAY=60)

DU_LIEU = {
    'lich_thi': [{'loai_ky_thi': 'CĐR Ngoại ngữ', 'dot': 'Đợt I năm học 2026-2027', 'ngay_thi': '05/01/2099',
                  'ca_thi': 'Ca 2', 'thoi_gian_thi': '9h40-11h20', 'phong_thi': 'C501',
                  'ngay_thi_noi': '06/01/2099', 'ca_thi_noi': 'Ca 1', 'phong_thi_noi': 'C402'}],
    'ket_qua': [
        {'loai_ky_thi': 'CĐR CNTT', 'dot': 'Đợt III 2025-2026', 'diem_trac_nghiem': 32, 'diem_thuc_hanh': '17,5',
         'diem_tong': 49.5, 'ghi_chu': 'Không đạt', 'hieu_luc_den': '14/12/2031'},
        {'loai_ky_thi': 'CĐR Ngoại ngữ', 'dot': 'Đợt IV', 'nghe': 19, 'doc': 29, 'viet': 22, 'noi': 23,
         'diem_tong': 93, 'ket_qua': 'Đạt (Bậc 3)'},
        {'loai_ky_thi': 'CĐR Ngoại ngữ', 'dot': 'Đợt IV', 'diem_tong': 0, 'ghi_chu': 'Vắng thi'},
        {'loai_ky_thi': 'TATC', 'Khóa': 'K70', 'Chuyên cần': 'Đạt', 'Điểm tổng': 85, 'Nhóm': '2026.03.01',
         'Ghi chú': 'Đủ điều kiện học tiếng Anh chính khóa'},
    ],
}


def resp(status=200, data=None):
    r = mock.Mock(status_code=status)
    r.json = lambda: data
    return r


class ChuanHoaKqtTests(TestCase):
    def test_loai_ky_thi(self):
        for loai, ma in (('CĐR Ngoại ngữ', 'CDR_NGOAI_NGU'), ('CDR_NN', 'CDR_NGOAI_NGU'), ('CĐR CNTT', 'CDR_TIN_HOC'),
                         ('Tin học', 'CDR_TIN_HOC'), ('TĐNN', 'TA_DAU_VAO'), ('Trình độ ngoại ngữ', 'TA_DAU_VAO'),
                         ('TATCPlus', 'TATC'), ('', '')):
            self.assertEqual(kqt.mon_thi(loai), ma, loai)

    def test_ket_qua(self):
        th, nn, vang, tatc = [kqt.chuan_hoa_ket_qua(x) for x in DU_LIEU['ket_qua']]
        self.assertEqual((th['mon_thi'], th['diem_thanh_phan_1'], th['diem_thanh_phan_2'], th['diem_tong']),
                         ('CDR_TIN_HOC', 32.0, 17.5, 49.5))
        self.assertFalse(th['ket_qua_dat'])
        self.assertEqual(th['ket_qua_chi_tiet'], '')                 # "Không đạt" không cần nhắc lại
        self.assertEqual(th['hieu_luc_den'], '14/12/2031')
        self.assertTrue(nn['ket_qua_dat'])
        self.assertEqual((nn['diem_thanh_phan_4'], nn['ket_qua_chi_tiet']), (23.0, 'Đạt (Bậc 3)'))
        self.assertEqual(vang['xep_loai'], 'Vắng thi')
        self.assertFalse(vang['ket_qua_dat'])
        self.assertEqual((tatc['mon_thi'], tatc['chuyen_can'], tatc['nhom'], tatc['diem_tong']),
                         ('TATC', 'Đạt', '2026.03.01', 85.0))
        self.assertTrue(tatc['ket_qua_dat'])

    def test_lich_thi(self):
        l = kqt.chuan_hoa_lich(DU_LIEU['lich_thi'][0])
        self.assertEqual((l['mon_thi'], l['ngay_thi'], l['gio_thi'], l['phong_thi_2']),
                         ('CDR_NGOAI_NGU', '05/01/2099', '9h40-11h20', 'C402'))
        self.assertIsNone(l['diem_tong'])


class GoiKqtTests(TestCase):
    def setUp(self):
        cache.clear()

    @override_settings(KQT_API_URL='')
    def test_chua_ket_noi_tra_none_khong_goi_mang(self):
        with mock.patch('gateway.kqt.requests.get') as g:
            self.assertIsNone(kqt.lay_cua_sinh_vien('2521050331'))
        g.assert_not_called()

    @override_settings(**KQT)
    def test_goi_dung_dia_chi_khoa_va_luu_tam(self):
        with mock.patch('gateway.kqt.requests.get', return_value=resp(200, DU_LIEU)) as g:
            a = kqt.lay_cua_sinh_vien('2521050331')
            b = kqt.lay_cua_sinh_vien('2521050331')
        g.assert_called_once()
        self.assertEqual(g.call_args.args[0], 'https://kqt.example/api/cdr/v1/sinh-vien/2521050331')
        self.assertEqual(g.call_args.kwargs['headers']['X-Api-Key'], 'k')
        self.assertEqual((len(a['lich_thi']), len(a['ket_qua'])), (1, 4))
        self.assertEqual(a, b)

    @override_settings(**KQT)
    def test_loi_va_khong_co_du_lieu(self):
        with mock.patch('gateway.kqt.requests.get', return_value=resp(500)):
            self.assertIsNone(kqt.lay_cua_sinh_vien('2521050331'))          # lỗi -> dùng dữ liệu nội bộ
        with mock.patch('gateway.kqt.requests.get', side_effect=requests.Timeout):
            self.assertIsNone(kqt.lay_cua_sinh_vien('2521050332'))
        with mock.patch('gateway.kqt.requests.get', return_value=resp(404)):
            self.assertEqual(kqt.lay_cua_sinh_vien('2521050333'), {'lich_thi': [], 'ket_qua': []})
        with mock.patch('gateway.kqt.requests.get') as g:
            self.assertIsNone(kqt.lay_cua_sinh_vien('../admin'))             # MSSV phải là chữ số
        g.assert_not_called()


TIEU_CHI = [
    {'id': 1, 'ten': 'Đại trà', 'chuong_trinh': 'DAI_TRA', 'bac_ngoai_ngu': 3, 'yeu_cau_tin_hoc': True,
     'hieu_luc_thang': 48, 'is_active': True},
    {'id': 2, 'ten': 'Chất lượng cao – Bậc 4', 'chuong_trinh': 'CLC', 'bac_ngoai_ngu': 4, 'bac_ngoai_ngu_moc_dakl': 3,
     'yeu_cau_tin_hoc': True, 'hieu_luc_thang': 48, 'is_active': True},
    {'id': 3, 'ten': 'Ngôn ngữ Anh', 'nganh': 7, 'bac_ngoai_ngu': 5, 'yeu_cau_tin_hoc': False, 'hieu_luc_thang': 48,
     'is_active': True},
    {'id': 4, 'ten': 'Tiêu chí cũ', 'bac_ngoai_ngu': 2, 'yeu_cau_tin_hoc': True, 'is_active': False},
]


def gia_get(url, ttl=60, timeout=8):
    return TIEU_CHI if url.endswith('tieu-chi/') else []


class TrangChuSinhVienTests(TestCase):
    def setUp(self):
        cache.clear()

    def _home(self):
        with mock.patch('gateway.views._cached_get_json', side_effect=gia_get), \
                mock.patch('gateway.views.parallel_get_json', return_value={}):
            return self.client.get('/')

    def test_khong_con_muc_sinh_vien_can_dat(self):
        r = self._home()
        self.assertNotContains(r, 'Sinh viên cần đạt')
        self.assertNotContains(r, 'home-cdr')
        self.assertNotContains(r, 'TĐNN: đạt từ 50 điểm')

    @override_settings(KQT_URL='https://kqt.cfi.humg.edu.vn')
    def test_tra_cuu_tren_trang_chu_mo_kqt(self):
        r = self._home()
        self.assertContains(r, 'href="https://kqt.cfi.humg.edu.vn" target="_blank" rel="noopener" class="home-quick-item"')

    @override_settings(TT_DIEN_THOAI='024.1234.5678', TT_VAN_PHONG='Phòng 401 nhà C')
    def test_lien_he_lay_tu_cau_hinh(self):
        r = self._home()
        self.assertContains(r, 'href="tel:02412345678"')
        self.assertContains(r, 'Phòng 401 nhà C')


@override_settings(**KQT)
class TraCuuChuyenKqtTests(TestCase):
    def test_khach_va_sinh_vien_sang_kqt(self):
        r = self.client.get('/tra-cuu/')
        self.assertRedirects(r, 'https://kqt.cfi.humg.edu.vn', fetch_redirect_response=False)
        u = make_user('2521050331', 'student')
        u.set_password(PW)
        u.save()
        self.client.login(username='2521050331', password=PW)
        r = self.client.get('/tra-cuu/?mssv=2521050331')
        self.assertRedirects(r, 'https://kqt.cfi.humg.edu.vn', fetch_redirect_response=False)

    def test_can_bo_van_tra_cuu_noi_bo(self):
        u = make_user('cbtc', 'staff')
        u.set_password(PW)
        u.save()
        self.client.login(username='cbtc', password=PW)
        with mock.patch('gateway.views.requests.get', return_value=resp(200, [])):
            r = self.client.get('/tra-cuu/')
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, 'students/tra_cuu.html')

    @override_settings(KQT_URL='')
    def test_chua_cau_hinh_kqt_thi_giu_trang_cu(self):
        r = self.client.get('/tra-cuu/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/dang-nhap/', r['Location'])


@override_settings(**KQT)
class TongQuanDungKqtTests(TestCase):
    def setUp(self):
        cache.clear()
        u = make_user('2521050331', 'student')
        u.set_password(PW)
        u.save()
        self.client.login(username='2521050331', password=PW)
        self.sv = {'id': 7, 'ma_sv': '2521050331', 'ho_ten': 'Nguyễn Văn Nam'}

    def _dashboard(self, kqt_resp):
        cdr = {'check_dat_ngoai_ngu': False, 'check_dat_tin_hoc': False, 'trang_thai_nn_label': 'Chưa thi',
               'trang_thai_th': 'KHONG_YEU_CAU', 'trang_thai_th_label': 'Không yêu cầu', 'tieu_chi': 'Ngôn ngữ Anh',
               'quy_dinh_ap_dung': 'QĐ 2323/2025 Điều 2', 'hieu_luc_thang': 48, 'moc': 'TOT_NGHIEP'}
        noi_bo = [{'id': 1, 'sinh_vien_id': 7, 'dot_thi': 3, 'mon_thi': 'CDR_NGOAI_NGU', 'diem_tong': 70,
                   'xep_loai': 'Chưa đạt', 'ket_qua_dat': False}]

        def par(urls, ttl=60, timeout=8):
            out = {}
            for u in urls:
                out[u] = (cdr if 'cdr-status' in u else noi_bo if 'lichsuthi' in u
                          else [{'id': 3, 'ten_dot': 'Đợt nội bộ', 'diem_dat': 85}] if 'dotthi' in u else [])
            return out
        with mock.patch('gateway.views._cached_get_json', return_value=[self.sv]), \
                mock.patch('gateway.views.parallel_get_json', side_effect=par), \
                mock.patch('gateway.views.requests.get', return_value=resp(200, [])), \
                mock.patch('gateway.kqt.requests.get', return_value=kqt_resp):
            return self.client.get('/dashboard/')

    def test_lich_va_ket_qua_lay_tu_kqt(self):
        r = self._dashboard(resp(200, DU_LIEU))
        self.assertContains(r, 'Lấy từ hệ thống tra cứu kết quả thi của Trung tâm')
        self.assertContains(r, 'Đợt I năm học 2026-2027')                 # lịch thi từ kqt
        self.assertContains(r, '(9h40-11h20)')
        self.assertContains(r, 'Đạt (Bậc 3)')
        self.assertContains(r, 'Hiệu lực đến 14/12/2031')
        self.assertContains(r, 'Chuyên cần')                              # kết quả TATC
        self.assertNotContains(r, 'Đợt nội bộ')                          # không trộn dữ liệu nội bộ
        # nội dung CĐR theo tiêu chí áp dụng cho sinh viên
        self.assertContains(r, 'Tiêu chí: Ngôn ngữ Anh')
        self.assertContains(r, 'không yêu cầu chuẩn CNTT')
        self.assertContains(r, 'Hoàn thành chuẩn ngoại ngữ trước khi công nhận tốt nghiệp')
        self.assertContains(r, 'có giá trị 48 tháng')
        self.assertNotContains(r, 'Theo QĐ 2323/QĐ-MĐC')
        self.assertContains(r, 'href="https://kqt.cfi.humg.edu.vn" target="_blank"')

    def test_kqt_loi_thi_dung_du_lieu_noi_bo(self):
        r = self._dashboard(resp(503))
        self.assertContains(r, 'Đợt nội bộ')
        self.assertContains(r, 'Đạt từ 85 điểm')                         # điểm đạt riêng của đợt
        self.assertNotContains(r, 'Lấy từ hệ thống tra cứu kết quả thi')


SLIDES = [
    {'id': 1, 'tieu_de': 'Lớp ôn chuẩn đầu ra', 'hinh_anh': '/media/cms/anh/b1.jpg', 'duong_dan': '/danh-sach-lop/',
     'dong_tren': 'Tuyển sinh lớp ôn luyện', 'dong_duoi': 'Khai giảng 01/2027', 'mo_ta': 'Học online buổi tối',
     'nhan': 'Ngoại ngữ, Tin học,  ,Online', 'nut_chinh': 'Đăng ký lớp', 'nut_phu': 'Xem lịch thi',
     'duong_dan_phu': '/lich-thi/', 'hien_chu': True, 'is_active': True},
    {'id': 2, 'tieu_de': 'Ảnh có sẵn chữ', 'hinh_anh': '/media/cms/anh/b2.jpg', 'duong_dan': '/nop-chung-chi/',
     'hien_chu': False, 'is_active': True},
    {'id': 3, 'tieu_de': 'Đã tắt', 'hinh_anh': '/media/cms/anh/b3.jpg', 'is_active': False},
]


class BannerTrangChuTests(TestCase):
    def setUp(self):
        cache.clear()

    def _home(self, sliders):
        def par(urls, ttl=60, timeout=8):
            return {u: (sliders if u.endswith('slider/') else []) for u in urls}
        with mock.patch('gateway.views._cached_get_json', side_effect=gia_get), \
                mock.patch('gateway.views.parallel_get_json', side_effect=par):
            return self.client.get('/')

    def test_banner_kieu_humg(self):
        r = self._home(SLIDES)
        self.assertContains(r, 'class="carousel slide carousel-fade"')
        self.assertContains(r, 'class="home-banner-img"', count=2)              # slider đã tắt không hiện
        self.assertContains(r, '<p class="home-banner-kicker">Tuyển sinh lớp ôn luyện</p>', html=False)
        self.assertContains(r, '<h2 class="home-banner-title">Lớp ôn chuẩn đầu ra</h2>', html=False)
        self.assertContains(r, '<span>Online</span>')                             # nhãn tách theo dấu phẩy, bỏ ô trống
        self.assertContains(r, 'href="/danh-sach-lop/" class="home-banner-btn"')
        self.assertContains(r, 'href="/lich-thi/" class="home-banner-btn is-orange"')
        self.assertContains(r, 'href="/nop-chung-chi/" class="stretched-link" aria-label="Ảnh có sẵn chữ"')
        self.assertContains(r, 'aria-label="Chuyển tới ảnh 2"')
        self.assertNotContains(r, 'aria-label="Chuyển tới ảnh 3"')
        self.assertContains(r, 'class="home-welcome"')                            # dải chào + đợt thi dưới banner
        self.assertNotContains(r, 'class="home-hero"')

    def test_chua_co_anh_thi_giu_khoi_gioi_thieu(self):
        r = self._home([])
        self.assertContains(r, 'class="home-hero"')
        self.assertNotContains(r, 'home-banner')


class QuanTriSliderTests(TestCase):
    def setUp(self):
        u = make_user('qtsl', 'admin')
        u.set_password(PW)
        u.save()
        self.client.login(username='qtsl', password=PW)

    def test_tai_anh_len_roi_luu_slider_du_truong(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        goi = []

        def fake(request, method, url, data=None, files=None, params=None):
            goi.append((method, url, data, files))
            if url.endswith('anh-tai-len/'):
                return resp(201, {'url': '/media/cms/anh/2026/12/b.jpg'})
            return resp(201, {'id': 9})
        anh = SimpleUploadedFile('b.jpg', b'\xff\xd8\xff\xe0' + b'0' * 50, content_type='image/jpeg')
        with mock.patch('gateway.views.call_api', side_effect=fake):
            r = self.client.post('/admin/sliders/add/', {
                'anh': anh, 'tieu_de': 'Lớp ôn', 'dong_tren': 'Tuyển sinh', 'nhan': 'A, B', 'nut_chinh': 'Đăng ký',
                'duong_dan': '/danh-sach-lop/', 'nut_phu': 'Lịch thi', 'duong_dan_phu': '/lich-thi/', 'thu_tu': '2',
                'is_active': 'on', 'hien_chu': 'on'})
        self.assertRedirects(r, '/admin/sliders/', fetch_redirect_response=False)
        self.assertTrue(goi[0][1].endswith('anh-tai-len/'))
        data = goi[1][2]
        self.assertEqual((data['hinh_anh'], data['dong_tren'], data['nut_phu'], data['thu_tu'], data['hien_chu']),
                         ('/media/cms/anh/2026/12/b.jpg', 'Tuyển sinh', 'Lịch thi', 2, True))

    def test_url_anh_duoc_luu_va_bao_loi_khi_thieu_anh(self):
        goi = []

        def fake(request, method, url, data=None, files=None, params=None):
            goi.append(data)
            return resp(201, {'id': 9})
        with mock.patch('gateway.views.call_api', side_effect=fake):
            self.client.post('/admin/sliders/add/', {'tieu_de': 'X', 'hinh_anh': 'https://example.com/a.jpg'})
            self.assertEqual(goi[-1]['hinh_anh'], 'https://example.com/a.jpg')      # trước đây URL ảnh bị bỏ qua
            self.assertFalse(goi[-1]['hien_chu'])
            n = len(goi)
            r = self.client.post('/admin/sliders/add/', {'tieu_de': 'Không ảnh'})
        self.assertEqual(len(goi), n)                                               # không gọi CMS
        self.assertContains(r, 'Cần chọn ảnh tải lên hoặc nhập URL ảnh.')
        self.assertContains(r, 'value="Không ảnh"')                                 # giữ lại chữ đã nhập


@override_settings(**KQT)
class LichThiChuyenKqtTests(TestCase):
    def test_khach_va_sinh_vien_xem_lich_thi_tren_kqt(self):
        r = self.client.get('/lich-thi/')
        self.assertRedirects(r, 'https://kqt.cfi.humg.edu.vn', fetch_redirect_response=False)
        u = make_user('2521050331', 'student')
        u.set_password(PW)
        u.save()
        self.client.login(username='2521050331', password=PW)
        r = self.client.get('/lich-thi/')
        self.assertRedirects(r, 'https://kqt.cfi.humg.edu.vn', fetch_redirect_response=False)

    def test_menu_lich_thi_mo_kqt(self):
        with mock.patch('gateway.views._cached_get_json', side_effect=gia_get), \
                mock.patch('gateway.views.parallel_get_json', return_value={}):
            r = self.client.get('/')
        self.assertContains(r, '<a href="https://kqt.cfi.humg.edu.vn" target="_blank" rel="noopener" >Lịch thi', html=False)
        self.assertNotContains(r, 'href="/lich-thi/"')

    def test_can_bo_van_xem_trang_lich_thi_noi_bo(self):
        u = make_user('cblt', 'staff')
        u.set_password(PW)
        u.save()
        self.client.login(username='cblt', password=PW)
        with mock.patch('gateway.views._cached_get_json', return_value=[]), \
                mock.patch('gateway.views.parallel_get_json', return_value={}):
            r = self.client.get('/lich-thi/')
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, 'students/lich_thi.html')
