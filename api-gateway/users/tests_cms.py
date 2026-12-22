"""Kiểm thử CMS trên Gateway: /media/ an toàn, phân quyền trang CMS & quản trị tệp, đếm lượt xem / chia sẻ,
chuyển tiếp tệp đính kèm, dọn tệp mồ côi.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users"""
import os
import shutil
import tempfile
import time
from unittest import mock

from django.test import TestCase, override_settings

from users.tests import make_user

PW = 'Trung#Tam2026'


def tao(username, role):
    u = make_user(username, role)
    u.set_password(PW)
    u.save()
    return u


def resp(status=200, data=None, content=b'', headers=None):
    r = mock.Mock(status_code=status, content=content, headers=headers or {})
    r.json = lambda: data
    r.iter_content = lambda n: iter([content])
    return r


class _MediaTam(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self._ov = override_settings(MEDIA_ROOT=self.media)
        self._ov.enable()

    def tearDown(self):
        self._ov.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def ghi(self, rel, data=b'x', tuoi=0):
        full = os.path.join(self.media, *rel.split('/'))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'wb') as f:
            f.write(data)
        if tuoi:
            t = time.time() - tuoi
            os.utime(full, (t, t))
        return full


class MediaAnToanTests(_MediaTam):
    def test_chi_phuc_vu_anh_cong_khai(self):
        self.ghi('cms/anh/2026/12/a.png', b'\x89PNG\r\n\x1a\n')
        self.ghi('chung_chi/2026/12/cc.pdf', b'%PDF-1.4')
        self.ghi('yeu_cau/2026/12/y.pdf', b'%PDF-1.4')
        r = self.client.get('/media/cms/anh/2026/12/a.png')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'image/png')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        for p in ('/media/chung_chi/2026/12/cc.pdf', '/media/yeu_cau/2026/12/y.pdf',
                  '/media/cms/anh/../../chung_chi/2026/12/cc.pdf', '/media/cms/anh/%2e%2e/%2e%2e/chung_chi/2026/12/cc.pdf'):
            self.assertEqual(self.client.get(p).status_code, 404, p)

    def test_svg_khong_hien_thi_truc_tiep(self):
        self.ghi('cms/anh/x.svg', b'<svg onload="alert(1)"/>')
        r = self.client.get('/media/cms/anh/x.svg')
        self.assertEqual(r['Content-Type'], 'application/octet-stream')
        self.assertTrue(r['Content-Disposition'].startswith('attachment'))

    def test_anh_dai_dien_can_dang_nhap(self):
        self.ghi('avatars/sv.jpg', b'\xff\xd8\xff')
        self.assertEqual(self.client.get('/media/avatars/sv.jpg').status_code, 404)
        tao('sv1', 'student')
        self.client.login(username='sv1', password=PW)
        self.assertEqual(self.client.get('/media/avatars/sv.jpg').status_code, 200)

    def test_bo_loc_template(self):
        from gateway.templatetags.avatar_filters import make_avatar_url
        from gateway.templatetags.humg_builtins import dung_luong, media_url
        self.assertEqual(media_url('http://student-service:8001/media/avatars/a.jpg'), '/media/avatars/a.jpg')
        self.assertEqual(make_avatar_url('http://127.0.0.1:8001/media/avatars/a.jpg', 'A'), '/media/avatars/a.jpg')
        self.assertEqual((dung_luong(500), dung_luong(2048), dung_luong(1572864), dung_luong(10 * 1048576)),
                         ('500 B', '2 KB', '1,5 MB', '10 MB'))


class PhanQuyenCmsTests(TestCase):
    URLS = ('/admin/cms/', '/admin/posts/', '/admin/posts/add/', '/admin/van-ban/', '/admin/cms/anh/')

    def test_chi_can_bo_trung_tam(self):
        for role in ('teacher', 'khoa', 'student'):
            tao(f'u_{role}', role)
            self.client.login(username=f'u_{role}', password=PW)
            for url in self.URLS:
                self.assertEqual(self.client.get(url).status_code, 403, f'{role} {url}')
            self.client.logout()

    def test_dashboard_chon_ky_va_khoang_tuy_chon(self):
        tao('nv3', 'staff')
        self.client.login(username='nv3', password=PW)
        tk = {'so_ngay': 183, 'tu_ngay': '2026-06-09', 'den_ngay': '2026-12-08', 'ky_ma': '6t', 'ten_ky': '6 tháng',
              'nhom': 'tuan', 'ky_truoc_tu': '2025-12-08', 'ky_truoc_den': '2026-06-08',
              'tong': {'so_bai': 3, 'bai_moi_trong_ky': 2}, 'ky': {'xem': 12, 'chia_se': 0, 'tai': 0},
              'ky_truoc': {'xem': 6, 'chia_se': 0, 'tai': 0}, 'theo_ngay': [],
              'chuoi': [{'nhan': '30/11–06/12', 'tu': '2026-11-30', 'den': '2026-12-06', 'xem': 7, 'chia_se': 0, 'tai': 0},
                        {'nhan': '07/12–08/12', 'tu': '2026-12-07', 'den': '2026-12-08', 'xem': 5, 'chia_se': 0, 'tai': 0}],
              'top_trong_ky': [], 'top_xem': [], 'top_chia_se': [], 'bai_moi': [], 'theo_kenh_chia_se': [], 'top_tep': [],
              'theo_danh_muc': [{'ten': 'Thông báo', 'so_bai': 3, 'bai_moi_ky': 2, 'xem': 40, 'chia_se': 1, 'xem_ky': 12, 'chia_se_ky': 0}],
              'theo_nguoi_dang': []}
        goi = []

        def fake(request, method, url, params=None, **kw):
            goi.append(dict(params or {}))
            return resp(200, tk)
        with mock.patch('gateway.cms_views.call_api', side_effect=fake):
            r = self.client.get('/admin/cms/?ky=6t&nhom=tuan')
        self.assertEqual(goi[-1], {'ky': '6t', 'nhom': 'tuan'})
        for nhan in ('7 ngày', '14 ngày', '1 tháng', '1 quý', '6 tháng', '1 năm'):
            self.assertContains(r, f'>{nhan}</a>')
        self.assertContains(r, 'href="?ky=6t&amp;nhom=tuan" class="btn btn-primary"')
        self.assertContains(r, 'Lượt xem theo tuần')
        self.assertContains(r, '09/06/2026 – 08/12/2026 (183 ngày)')
        self.assertContains(r, '100%')                                        # 12 so với 6 kỳ trước
        self.assertContains(r, '30/11/2026 – 06/12/2026')                     # bảng theo tuần
        self.assertContains(r, 'tổng 40')
        with mock.patch('gateway.cms_views.call_api', side_effect=fake):
            self.client.get('/admin/cms/?tu_ngay=2026-10-01&den_ngay=2026-11-30&nhom=thang')
        self.assertEqual(goi[-1], {'tu_ngay': '2026-10-01', 'den_ngay': '2026-11-30', 'nhom': 'thang'})

    def test_dashboard_khoang_sai_bao_loi_va_ve_mac_dinh(self):
        tao('nv4', 'staff')
        self.client.login(username='nv4', password=PW)
        lan = []

        def fake(request, method, url, params=None, **kw):
            lan.append(dict(params or {}))
            if 'tu_ngay' in (params or {}):
                return resp(400, {'tu_ngay': 'Ngày bắt đầu phải trước ngày kết thúc (và không sau hôm nay).'})
            return resp(200, {'so_ngay': 30, 'ky': {}, 'ky_truoc': {}, 'tong': {}})
        with mock.patch('gateway.cms_views.call_api', side_effect=fake):
            r = self.client.get('/admin/cms/?tu_ngay=2026-12-31&den_ngay=2026-01-01', follow=True)
        self.assertEqual(lan[-1], {})
        self.assertContains(r, 'Ngày bắt đầu phải trước ngày kết thúc')

    def test_quan_tri_tep_chi_admin(self):
        tao('nv', 'staff')
        self.client.login(username='nv', password=PW)
        self.assertEqual(self.client.get('/admin/he-thong/tep/').status_code, 403)
        self.assertEqual(self.client.post('/admin/he-thong/tep/don/', {'tat_ca': '1'}).status_code, 403)

    def test_dashboard_va_danh_sach_hien_thi(self):
        tao('nv2', 'staff')
        self.client.login(username='nv2', password=PW)
        tk = {'so_ngay': 30, 'tong': {'so_bai': 3, 'da_dang': 2, 'nhap': 1, 'hen_gio': 0, 'luot_xem': 9},
              'ky': {'xem': 5, 'chia_se': 1, 'tai': 2}, 'ky_truoc': {'xem': 4, 'chia_se': 0, 'tai': 0},
              'theo_ngay': [{'ngay': '2026-12-07', 'xem': 5, 'chia_se': 1, 'tai': 2}],
              'top_trong_ky': [{'id': 1, 'tieu_de': 'Lịch thi CĐR', 'slug': 'lich-thi', 'ten_nguoi_dang': 'Trung', 'xem': 5, 'chia_se': 1}],
              'top_xem': [], 'top_chia_se': [], 'bai_moi': [], 'theo_danh_muc': [{'ten': 'Thông báo', 'so_bai': 3, 'xem': 9, 'chia_se': 1}],
              'theo_nguoi_dang': [{'tai_khoan': 'nv2', 'ten': 'Trung', 'so_bai': 3, 'xem': 9, 'chia_se': 1}],
              'theo_kenh_chia_se': [{'kenh': 'Facebook', 'so': 1}], 'top_tep': []}
        with mock.patch('gateway.cms_views.call_api', return_value=resp(200, tk)):
            r = self.client.get('/admin/cms/?ngay=30')
        self.assertContains(r, 'Lịch thi CĐR')
        self.assertContains(r, '25%')                                     # 5 so với 4 lượt kỳ trước
        ds = {'count': 1, 'results': [{'id': 1, 'tieu_de': 'Bài A', 'slug': 'bai-a', 'trang_thai': 'HEN_GIO',
                                       'ten_nguoi_dang': 'Nguyễn Hồng Trung', 'luot_xem': 4, 'luot_chia_se': 2, 'so_tep': 3,
                                       'category': None, 'ngay_dang': '2026-12-08T08:00:00+07:00'}]}

        def fake(request, method, url, **kw):
            if 'thong-ke' in url:
                return resp(200, tk)
            if 'nguoi-dang' in url or 'danhmuc' in url:
                return resp(200, [])
            return resp(200, ds)
        with mock.patch('gateway.cms_views.call_api', side_effect=fake):
            r = self.client.get('/admin/posts/?trang_thai=HEN_GIO')
        self.assertContains(r, 'Nguyễn Hồng Trung')
        self.assertContains(r, 'Hẹn giờ')


class CongThongTinTests(TestCase):
    BAI = {'id': 7, 'tieu_de': 'Thông báo thi', 'slug': 'thong-bao-thi', 'noi_dung': '<p>x</p>', 'trang_thai': 'DA_DANG',
           'ten_nguoi_dang': 'Nguyễn Hồng Trung', 'don_vi_nguoi_dang': 'CFI HUMG', 'luot_xem': 10,
           'luot_chia_se': 0, 'category': None, 'ngay_dang': '2026-12-01T08:00:00+07:00',
           'updated_at': '2026-12-01T08:00:00+07:00', 'anh_hien_thi': '', 'anh_bia_url': '',
           'tep_dinh_kem': [{'id': 3, 'ten_goc': 'Lịch thi.pdf', 'kich_thuoc': 2048, 'la_pdf': True, 'hien_thi_pdf': True,
                             'luot_tai': 0}, {'id': 4, 'ten_goc': 'Mẫu đơn.docx', 'kich_thuoc': 1024, 'la_pdf': False,
                                              'hien_thi_pdf': True, 'luot_tai': 1}]}

    def _get(self, url, **kw):
        if 'slug' in (kw.get('params') or {}):
            return resp(200, [self.BAI])
        return resp(200, [])

    def test_chi_tiet_hien_nguoi_dang_tep_va_dem_mot_lan(self):
        with mock.patch('gateway.cms_views.requests.get', side_effect=self._get), \
                mock.patch('gateway.cms_views.requests.post', return_value=resp(200, {'luot_xem': 11})) as post:
            r = self.client.get('/tin-tuc/thong-bao-thi/', HTTP_USER_AGENT='Mozilla/5.0')
            self.client.get('/tin-tuc/thong-bao-thi/', HTTP_USER_AGENT='Mozilla/5.0')
        self.assertContains(r, 'Nguyễn Hồng Trung')
        self.assertContains(r, 'Lịch thi.pdf')
        self.assertContains(r, 'data-src="/tin-tuc/tep/3/xem/"')          # trình xem PDF
        self.assertNotContains(r, 'data-src="/tin-tuc/tep/4/xem/"')       # docx không có trình xem
        self.assertContains(r, '11 lượt xem')
        self.assertEqual(post.call_count, 1)                              # lần 2 cùng phiên không đếm

    def test_bot_khong_duoc_dem(self):
        with mock.patch('gateway.cms_views.requests.get', side_effect=self._get), \
                mock.patch('gateway.cms_views.requests.post') as post:
            self.client.get('/tin-tuc/thong-bao-thi/', HTTP_USER_AGENT='facebookexternalhit/1.1')
        post.assert_not_called()

    def test_chia_se_loc_trung(self):
        with mock.patch('gateway.cms_views.requests.get', side_effect=self._get), \
                mock.patch('gateway.cms_views.requests.post', return_value=resp(200, {'luot_chia_se': 1})) as post:
            for _ in range(3):
                r = self.client.post('/tin-tuc/thong-bao-thi/chia-se/', {'kenh': 'facebook'}, HTTP_USER_AGENT='Mozilla/5.0')
            self.client.post('/tin-tuc/thong-bao-thi/chia-se/', {'kenh': 'sao_chep'}, HTTP_USER_AGENT='Mozilla/5.0')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(post.call_count, 2)

    def test_tai_tep_dung_ten_goc_va_buoc_tai_ve(self):
        docx = resp(200, content=b'PK\x03\x04', headers={'Content-Type': 'application/octet-stream',
                                                          'X-Ten-Tep': 'M%E1%BA%ABu%20%C4%91%C6%A1n.docx'})
        with mock.patch('gateway.cms_views.requests.get', return_value=docx) as g:
            r = self.client.get('/tin-tuc/tep/4/tai/', HTTP_USER_AGENT='Mozilla/5.0')
            self.client.get('/tin-tuc/tep/4/tai/', HTTP_USER_AGENT='Mozilla/5.0')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r['Content-Disposition'].startswith('attachment'))
        self.assertIn("filename*=utf-8''M%E1%BA%ABu%20%C4%91%C6%A1n.docx", r['Content-Disposition'])
        self.assertEqual(g.call_args_list[0].kwargs['params'], {'dem': 1})
        self.assertIsNone(g.call_args_list[1].kwargs['params'])          # lần tải thứ 2 trong phiên không cộng

    def test_xem_pdf_inline_nhung_html_thi_khong(self):
        pdf = resp(200, content=b'%PDF', headers={'Content-Type': 'application/pdf', 'X-Ten-Tep': 'a.pdf'})
        html = resp(200, content=b'<script>', headers={'Content-Type': 'text/html', 'X-Ten-Tep': 'a.html'})
        with mock.patch('gateway.cms_views.requests.get', return_value=pdf):
            self.assertTrue(self.client.get('/tin-tuc/tep/3/xem/')['Content-Disposition'].startswith('inline'))
        with mock.patch('gateway.cms_views.requests.get', return_value=html):
            r = self.client.get('/tin-tuc/tep/3/xem/')
        self.assertEqual(r['Content-Type'], 'application/octet-stream')
        self.assertTrue(r['Content-Disposition'].startswith('attachment'))


class QuanTriTepTests(_MediaTam):
    def setUp(self):
        super().setUp()
        tao('qt', 'admin')
        self.client.login(username='qt', password=PW)
        self.ghi('chung_chi/2026/01/dang_dung.pdf', b'%PDF', tuoi=86400)
        self.ghi('chung_chi/2026/01/mo_coi.pdf', b'%PDF-orphan', tuoi=86400)
        self.ghi('cms/tep/2026/12/moi_tai.pdf', b'%PDF', tuoi=60)

    def _svc(self, loi=False):
        def get(url, **kw):
            cert = 'certificate' in url or ':8004' in url
            if loi and cert:
                raise __import__('requests').ConnectionError()
            if cert:
                return resp(200, {'tep': [{'path': 'chung_chi/2026/01/dang_dung.pdf', 'nguon': 'certificates.ChungChi.file'},
                                          {'path': 'chung_chi/2026/01/da_mat.pdf', 'nguon': 'certificates.ChungChi.file'}]})
            return resp(200, {'tep': []})
        return get

    def test_thong_ke_mo_coi_va_mat_tep(self):
        with mock.patch('gateway.file_admin_views.requests.get', side_effect=self._svc()):
            r = self.client.get('/admin/he-thong/tep/?tt=mo_coi')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['mo_coi_so'], 1)                      # tệp mới tải < 1 giờ không tính
        self.assertEqual([f['path'] for f in r.context['files']], ['chung_chi/2026/01/mo_coi.pdf'])
        self.assertEqual(r.context['mat_tep_so'], 1)

    def test_don_mo_coi_vao_thung_rac_va_khoi_phuc(self):
        with mock.patch('gateway.file_admin_views.requests.get', side_effect=self._svc()):
            self.client.post('/admin/he-thong/tep/don/', {'p': ['chung_chi/2026/01/mo_coi.pdf',
                                                                'chung_chi/2026/01/dang_dung.pdf', '../../etc/passwd']})
        self.assertFalse(os.path.exists(os.path.join(self.media, 'chung_chi/2026/01/mo_coi.pdf')))
        self.assertTrue(os.path.exists(os.path.join(self.media, 'chung_chi/2026/01/dang_dung.pdf')))   # đang dùng: giữ
        rac = os.path.join(self.media, '.thung_rac')
        lo = os.listdir(rac)[0]
        self.assertTrue(os.path.exists(os.path.join(rac, lo, 'chung_chi/2026/01/mo_coi.pdf')))
        self.client.post('/admin/he-thong/tep/thung-rac/', {'hanh_dong': 'khoi_phuc', 'p': [f'{lo}/chung_chi/2026/01/mo_coi.pdf']})
        self.assertTrue(os.path.exists(os.path.join(self.media, 'chung_chi/2026/01/mo_coi.pdf')))

    def test_service_loi_thi_khong_don(self):
        with mock.patch('gateway.file_admin_views.requests.get', side_effect=self._svc(loi=True)):
            r = self.client.get('/admin/he-thong/tep/')
            self.assertEqual(r.context['mo_coi_so'], 0)
            self.client.post('/admin/he-thong/tep/don/', {'tat_ca': '1'})
        self.assertTrue(os.path.exists(os.path.join(self.media, 'chung_chi/2026/01/mo_coi.pdf')))

    def test_tai_tep_chan_duong_dan_ngoai(self):
        self.assertEqual(self.client.get('/admin/he-thong/tep/tai/', {'p': '../../etc/passwd'}).status_code, 404)
        r = self.client.get('/admin/he-thong/tep/tai/', {'p': 'chung_chi/2026/01/mo_coi.pdf'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r['Content-Disposition'].startswith('attachment'))
