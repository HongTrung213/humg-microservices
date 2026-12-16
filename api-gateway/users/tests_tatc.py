"""Kết quả học Tiếng Anh tăng cường (TATC) và danh sách đủ điều kiện học tiếng Anh chính khóa (gửi Phòng ĐT).
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users.tests_tatc"""
from io import BytesIO
from unittest import mock

from django.contrib.messages import get_messages
from django.test import TestCase
from openpyxl import load_workbook

from users.tests import make_user

PW = 'Kt#9vQ2mLp4x'


def resp(status=200, data=None):
    r = mock.Mock(status_code=status)
    r.json = lambda: data
    return r


def dang_nhap(client, username, role, **profile):
    u = make_user(username, role, **profile)
    u.set_password(PW)
    u.save()
    client.login(username=username, password=PW)
    return u


DOT_TATC = {'id': 7, 'ma_dot': 'TATC-IV-2025-2026', 'ten_dot': 'Đợt IV năm học 2025-2026 – Kết quả học TATC', 'loai': 'TATC',
            'ngay_bat_dau': '2026-04-15', 'ngay_ket_thuc': '2026-04-25', 'nam_hoc': '2025-2026', 'thi_thu': False, 'diem_dat': None}
DOT_TDNN = {'id': 3, 'ma_dot': 'TDNN-I-2025-2026', 'ten_dot': 'Đợt I – TĐNN', 'loai': 'TDNN',
            'ngay_bat_dau': '2025-09-10', 'ngay_ket_thuc': '2025-09-12', 'thi_thu': False, 'so_qd_cong_nhan': '88/QĐ-MĐC'}
DOT_TDNN_TT = {'id': 4, 'ma_dot': 'TDNN-TT', 'ten_dot': 'TĐNN thi thử', 'loai': 'TDNN',
               'ngay_bat_dau': '2025-08-01', 'ngay_ket_thuc': '2025-08-01', 'thi_thu': True}
SV = [
    {'id': 1, 'ma_sv': '2621040242', 'ho_ten': 'Phạm Dương Huy', 'lop': 'DCKTXD71A', 'khoa_hoc': 'K71', 'khoa_info': {'ten_khoa': 'Xây dựng'}},
    {'id': 2, 'ma_sv': '2621040086', 'ho_ten': 'Ngô Quỳnh Anh', 'lop': 'DCKTXD71A', 'khoa_hoc': 'K71'},
    {'id': 3, 'ma_sv': '2521060516', 'ho_ten': 'Đoàn Vũ Duy', 'lop': 'DCCTKT70B', 'khoa_hoc': 'K70'},
    {'id': 4, 'ma_sv': '2521070227', 'ho_ten': 'Nguyễn Văn Việt', 'lop': 'DCDT70', 'khoa_hoc': 'K70'},
]
LICH_SU = [
    # SV1: TĐNN trượt, sau đó học TATC đạt -> đủ (căn cứ TATC)
    {'id': 10, 'sinh_vien_id': 1, 'dot_thi': 3, 'mon_thi': 'TA_DAU_VAO', 'diem_tong': 30, 'ket_qua_dat': False},
    {'id': 11, 'sinh_vien_id': 1, 'dot_thi': 7, 'mon_thi': 'TATC', 'diem_tong': 77.75, 'chuyen_can': 'Đạt',
     'nhom': '2026.04.15', 'ket_qua_dat': True},
    # SV2: TATC không đủ (điểm thấp)
    {'id': 12, 'sinh_vien_id': 2, 'dot_thi': 7, 'mon_thi': 'TATC', 'diem_tong': 45.25, 'chuyen_can': 'Đạt', 'ket_qua_dat': False},
    # SV3: TĐNN đạt -> đủ (căn cứ TĐNN)
    {'id': 13, 'sinh_vien_id': 3, 'dot_thi': 3, 'mon_thi': 'TA_DAU_VAO', 'diem_tong': 62, 'ket_qua_dat': True},
    # SV4: chỉ đạt ở đợt thi thử -> không tính, không có trong danh sách
    {'id': 14, 'sinh_vien_id': 4, 'dot_thi': 4, 'mon_thi': 'TA_DAU_VAO', 'diem_tong': 80, 'ket_qua_dat': True},
    # Môn khác không tính
    {'id': 15, 'sinh_vien_id': 4, 'dot_thi': 9, 'mon_thi': 'CDR_TIN_HOC', 'diem_tong': 80, 'ket_qua_dat': True},
]


def fake_api(request, method, url, data=None, files=None, params=None):
    if 'lichsuthi/' in url:
        mons = (params or {}).get('mon_thi', '').split(',')
        return resp(200, [x for x in LICH_SU if not mons[0] or x['mon_thi'] in mons])
    if url.endswith('dotthi/'):
        return resp(200, [DOT_TATC, DOT_TDNN, DOT_TDNN_TT])
    return resp(404, {})


def fake_par(request, urls, ttl=60, timeout=30):
    return {u: SV for u in urls}


class DotTatcTests(TestCase):
    def setUp(self):
        dang_nhap(self.client, 'cbtatc', 'staff')

    def test_tao_dot_tatc(self):
        goi = []

        def fake(request, method, url, data=None, files=None, params=None):
            goi.append((method, url, data))
            return resp(201, {'id': 7, 'ma_dot': data['ma_dot']})
        with mock.patch('gateway.views.call_api', side_effect=fake):
            r = self.client.post('/admin/dot-thi/create/', {'loai': 'TATC', 'so_dot': '4', 'nam_hoc': '2025-2026',
                                                             'ngay_bat_dau': '2026-04-15', 'ngay_ket_thuc': '2026-04-25'})
        self.assertRedirects(r, '/admin/dot-thi/7/', fetch_redirect_response=False)
        data = goi[0][2]
        self.assertEqual(data['loai'], 'TATC')
        self.assertTrue(data['ma_dot'].startswith('TATC'))
        self.assertIn('Tiếng Anh tăng cường', data['ten_dot'])
        self.assertTrue(any('kết quả học TATC' in str(m) for m in get_messages(r.wsgi_request)))

    def test_trang_chi_tiet_dot_tatc(self):
        ls = [dict(x, dot_thi=7) for x in LICH_SU if x['dot_thi'] == 7]

        def fake(request, method, url, data=None, files=None, params=None):
            if url.endswith('dotthi/7/'):
                return resp(200, dict(DOT_TATC))
            return resp(200, ls)
        with mock.patch('gateway.views.call_api', side_effect=fake), \
                mock.patch('gateway.views.parallel_api_get', side_effect=fake_par):
            r = self.client.get('/admin/dot-thi/7/')
        self.assertContains(r, 'Import kết quả học')
        self.assertNotContains(r, 'Import lịch thi')
        self.assertContains(r, 'đủ điều kiện học TA chính khóa')
        self.assertContains(r, 'Phạm Dương Huy')
        self.assertContains(r, '2026.04.15')
        self.assertNotContains(r, 'QĐ công nhận kết quả:')
        with mock.patch('gateway.views.call_api', return_value=resp(200, dict(DOT_TATC))):
            r = self.client.get('/admin/dot-thi/7/import/lich-thi/')
        self.assertRedirects(r, '/admin/dot-thi/7/import/diem/', fetch_redirect_response=False)

    def test_trang_import_tatc(self):
        with mock.patch('gateway.views.call_api', return_value=resp(200, dict(DOT_TATC))):
            r = self.client.get('/admin/dot-thi/7/import/diem/')
        self.assertContains(r, 'Import kết quả học Tiếng Anh tăng cường (TATC)')
        self.assertContains(r, 'chuyên cần Đạt')
        self.assertContains(r, 'Check HP')


class TaChinhKhoaTests(TestCase):
    def _get(self, qs=''):
        with mock.patch('gateway.ta_chinh_khoa_views.call_api', side_effect=fake_api), \
                mock.patch('gateway.ta_chinh_khoa_views.parallel_api_get', side_effect=fake_par):
            return self.client.get('/admin/ta-chinh-khoa/' + qs)

    def test_danh_sach_va_can_cu(self):
        dang_nhap(self.client, 'phongdt1', 'phong_dt')
        r = self._get()
        self.assertEqual(r.status_code, 200)
        c = r.context
        self.assertEqual((c['tong'], c['du'], c['khong'], c['du_tdnn'], c['du_tatc']), (3, 2, 1, 1, 1))
        rows = {x['ma_sv']: x for x in c['page'].object_list}
        self.assertNotIn('2521070227', rows)                       # chỉ đạt thi thử
        self.assertEqual((rows['2621040242']['nguon'], rows['2621040242']['du'], rows['2621040242']['so_lan']), ('TATC', True, 2))
        self.assertEqual((rows['2521060516']['nguon'], rows['2521060516']['so_qd']), ('TĐNN', '88/QĐ-MĐC'))
        self.assertFalse(rows['2621040086']['du'])
        r = self._get('?trang_thai=du&nguon=TATC')
        self.assertEqual([x['ma_sv'] for x in r.context['page'].object_list], ['2621040242'])

    def test_xuat_excel(self):
        dang_nhap(self.client, 'cbtc2', 'staff')
        r = self._get('?xuat=1')
        self.assertEqual(r['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ['Du dieu kien', 'Chua du dieu kien'])
        ws = wb['Du dieu kien']
        self.assertIn('ĐỦ ĐIỀU KIỆN HỌC TIẾNG ANH CHÍNH KHÓA', ws['A2'].value)
        ma = [ws.cell(row=i, column=2).value for i in range(5, ws.max_row + 1)]
        self.assertEqual(sorted(ma), ['2521060516', '2621040242'])
        self.assertEqual(wb['Chua du dieu kien'].cell(row=5, column=2).value, '2621040086')

    def test_sinh_vien_khong_xem_duoc(self):
        dang_nhap(self.client, '2621040242', 'student')
        r = self._get()
        self.assertIn(r.status_code, (302, 403))

    def test_menu_co_muc_moi(self):
        dang_nhap(self.client, 'cbtc3', 'staff')
        r = self._get()
        self.assertContains(r, 'Đủ điều kiện học TA chính khóa')


class NopChungChiTaiTrungTamTests(TestCase):
    """Quy trình hiện hành: sinh viên nộp đơn + chứng chỉ tại Trung tâm; danh sách đã duyệt được nhập vào phần mềm."""
    SV = {'id': 5, 'ma_sv': '2521050010', 'ho_ten': 'Lê Văn Bình', 'khoa_hoc': 'K70'}
    DA_CONG_NHAN = [{'id': 1, 'sinh_vien_id': 5, 'so_chung_chi': 'VSTEP-001', 'ngay_cap': '2026-05-01', 'trang_thai': 'DAT',
                     'trang_thai_display': 'Đã công nhận', 'danh_muc': {'ten_danh_muc': 'VSTEP bậc 3', 'loai': 'NGOAI_NGU'}}]

    def setUp(self):
        dang_nhap(self.client, '2521050010', 'student')

    def _get(self):
        with mock.patch('gateway.cert_views._sinh_vien_cua', return_value=self.SV), \
                mock.patch('gateway.cert_views.requests.get', return_value=resp(200, self.DA_CONG_NHAN)):
            return self.client.get('/nop-chung-chi/')

    def test_mac_dinh_khong_nop_online(self):
        r = self._get()
        self.assertContains(r, 'Cách nộp chứng chỉ')
        self.assertContains(r, 'bản gốc')
        self.assertContains(r, 'VSTEP bậc 3')                 # chứng chỉ đã được ghi nhận vẫn hiện
        self.assertNotContains(r, 'name="file_minh_chung"')
        self.assertContains(r, 'Chứng chỉ của tôi')            # menu đổi tên
        with mock.patch('gateway.cert_views._sinh_vien_cua', return_value=self.SV), \
                mock.patch('gateway.cert_views.requests.post') as post:
            r = self.client.post('/nop-chung-chi/', {'danh_muc_id': 1, 'so_chung_chi': 'X1', 'ngay_cap': '2026-06-01'})
        post.assert_not_called()
        self.assertRedirects(r, '/nop-chung-chi/', fetch_redirect_response=False)
        self.assertTrue(any('trực tiếp tại Trung tâm' in str(m) for m in get_messages(r.wsgi_request)))

    def test_bat_lai_nop_online(self):
        from django.test import override_settings
        with override_settings(SV_NOP_CHUNG_CHI_ONLINE=True):
            r = self._get()
        self.assertContains(r, 'name="file_minh_chung"')
        self.assertNotContains(r, 'Cách nộp chứng chỉ')


class XoaCacheSauKhiNhapTests(TestCase):
    def test_nhap_xong_trang_quan_tri_lay_du_lieu_moi(self):
        from django.core.cache import cache
        from django.test import RequestFactory
        from gateway import views
        cache.clear()
        req = RequestFactory().get('/')
        req.user = make_user('cbcache', 'staff')
        req.session = {}
        goi = []

        def fake_get(url, headers=None, timeout=None):
            goi.append(url)
            return resp(200, [{'id': len(goi)}])
        with mock.patch('gateway.views.requests.get', side_effect=fake_get), \
                mock.patch('gateway.views._auth_headers', return_value={}):
            a = views.parallel_api_get(req, ['http://sv/api/sinhvien/'], ttl=120)
            b = views.parallel_api_get(req, ['http://sv/api/sinhvien/'], ttl=120)
            views.xoa_cache_du_lieu()
            c = views.parallel_api_get(req, ['http://sv/api/sinhvien/'], ttl=120)
        self.assertEqual(len(goi), 2)                       # lần 2 dùng bản lưu tạm, sau khi nhập thì lấy lại
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_tong_quan_sinh_vien_va_bo_xet_cdr_lay_du_lieu_moi(self):
        """Lưu tạm theo token dịch vụ (Tổng quan sinh viên) cũng đổi phiên bản; student-service được báo bỏ lưu tạm."""
        from django.core.cache import cache
        from gateway import views
        cache.clear()
        goi, bao = [], []

        def fake_get(url, headers=None, timeout=None, params=None):
            goi.append(url)
            return resp(200, [{'id': len(goi)}])
        with mock.patch('gateway.views.requests.get', side_effect=fake_get), \
                mock.patch('gateway.views.requests.post', side_effect=lambda url, **kw: bao.append(url)):
            a = views._cached_get_json('http://ce/api/chungchi/?sinh_vien_id=1')
            b = views._cached_get_json('http://ce/api/chungchi/?sinh_vien_id=1')
            views.xoa_cache_du_lieu()
            c = views._cached_get_json('http://ce/api/chungchi/?sinh_vien_id=1')
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertTrue(bao and bao[0].endswith('cdr/lam-moi/'))


class BieuDoKetQuaTheoDotTests(TestCase):
    """Báo cáo phân tích: biểu đồ Đạt / Chưa đạt của các đợt đã có kết quả (bỏ đợt thi thử, đợt chưa thi)."""

    def test_bieu_do_ket_qua_theo_dot(self):
        dang_nhap(self.client, 'cbbaocao', 'staff')
        dot_sap = {'id': 8, 'loai': 'CDR_TH', 'so_dot': 3, 'nam_hoc': '2099-2100', 'ngay_bat_dau': '2099-01-16', 'thi_thu': False}
        dot_tdnn = dict(DOT_TDNN, so_dot=1, nam_hoc='2025-2026')
        def fake_par(urls, ttl=60, timeout=8):
            return {u: ([{'diem_tong': 62, 'ket_qua_dat': True}, {'diem_tong': 30, 'ket_qua_dat': False},
                         {'diem_tong': None, 'xep_loai': ''}] if 'dot_thi=3' in u else []) for u in urls}

        with mock.patch('gateway.views.call_api', return_value=resp(200, [])), \
                mock.patch('gateway.views._cached_get_json', return_value=[dot_tdnn, DOT_TDNN_TT, dot_sap]), \
                mock.patch('gateway.views.parallel_get_json', side_effect=fake_par):
            r = self.client.get('/admin/report-dashboard/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['ket_qua_dot_thi_data'],
                         '{"labels": ["TĐNN đợt 1 2025-2026"], "dau": [1], "truot": [1]}')


class HoTenCanBoTests(TestCase):
    """Tên cán bộ hiện theo thứ tự Việt: Họ và đệm + Tên (last_name + first_name), như form Người dùng & vai trò."""

    def test_ho_ten_theo_thu_tu_viet(self):
        u = make_user('cbten', 'staff')
        u.last_name, u.first_name = 'Nguyễn Thu', 'Hà'
        self.assertEqual(u.get_full_name(), 'Nguyễn Thu Hà')
        u.last_name = ''
        self.assertEqual(u.get_full_name(), 'Hà')
