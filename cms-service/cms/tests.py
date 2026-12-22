"""Kiểm thử CMS: bài chưa xuất bản / văn bản đã ẩn không lộ ra cổng thông tin.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test cms"""
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from .models import BaiViet, VanBanQuyChe


def bearer(role):
    t = AccessToken()
    t['user_id'] = 1
    t['role'] = role
    return f'Bearer {t}'


class BanNhapTests(TestCase):
    def setUp(self):
        BaiViet.objects.create(tieu_de='Công khai', noi_dung='a', slug='cong-khai', is_published=True)
        BaiViet.objects.create(tieu_de='Bản nháp', noi_dung='b', slug='ban-nhap', is_published=False)
        VanBanQuyChe.objects.create(tieu_de='Đã ẩn', slug='da-an', is_active=False)
        self.c = APIClient()

    def slugs(self, url, role=None):
        self.c.credentials(**({'HTTP_AUTHORIZATION': bearer(role)} if role else {}))
        data = self.c.get(url).json()
        data = data.get('results', data) if isinstance(data, dict) else data
        return {x['slug'] for x in data}

    def test_khach_va_cong_thong_tin_khong_thay_ban_nhap(self):
        for role in (None, 'service'):
            self.assertEqual(self.slugs('/api/baiviet/', role), {'cong-khai'})
            self.assertEqual(self.slugs('/api/baiviet/?slug=ban-nhap', role), set())
            self.assertEqual(self.slugs('/api/van-ban/?slug=da-an', role), set())

    def test_can_bo_thay_ban_nhap(self):
        self.assertEqual(self.slugs('/api/baiviet/', 'staff'), {'cong-khai', 'ban-nhap'})


# ---------------------------------------------------------------------------------------------------------
# Thống kê, người đăng, tệp đính kèm (nhiều tệp), tìm kiếm không dấu, hẹn giờ
# ---------------------------------------------------------------------------------------------------------
import io  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from datetime import timedelta  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import override_settings  # noqa: E402
from django.utils import timezone  # noqa: E402

from .models import AnhTaiLen, LuotChiaSe, TepDinhKem, ThongKeNgay  # noqa: E402

PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'


def bearer_user(role, username='canbo1'):
    t = AccessToken()
    t['user_id'] = 7
    t['role'] = role
    t['username'] = username
    return f'Bearer {t}'


def png_bytes():
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (4, 4), (200, 0, 0)).save(b, 'PNG')
    return b.getvalue()


class _MediaTam(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self._ov = override_settings(MEDIA_ROOT=self.media)
        self._ov.enable()
        self.c = APIClient()

    def tearDown(self):
        self._ov.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def as_(self, role, username='canbo1'):
        self.c.credentials(HTTP_AUTHORIZATION=bearer_user(role, username))
        return self.c


class BaiVietMoRongTests(_MediaTam):
    def test_nguoi_dang_lay_tu_token_va_ten_hien_thi(self):
        r = self.as_('staff', 'nv.trung').post('/api/baiviet/', {
            'tieu_de': 'Thông báo lịch thi Đợt 1', 'noi_dung': '<p>x</p>', 'ten_nguoi_dang': 'Nguyễn Hồng Trung',
            'nguoi_dang': 'gia_mao', 'luot_xem': 999}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        b = BaiViet.objects.get(pk=r.json()['id'])
        self.assertEqual(b.nguoi_dang, 'nv.trung')          # không giả mạo được tài khoản
        self.assertEqual(b.ten_nguoi_dang, 'Nguyễn Hồng Trung')
        self.assertEqual(b.luot_xem, 0)                       # không tự đặt lượt xem
        self.assertEqual(b.slug, 'thong-bao-lich-thi-dot-1')  # slug tiếng Việt tự sinh
        r2 = self.as_('staff').post('/api/baiviet/', {'tieu_de': 'Thông báo lịch thi Đợt 1', 'noi_dung': 'y'},
                                    format='json')
        self.assertEqual(r2.json()['slug'], 'thong-bao-lich-thi-dot-1-2')

    def test_khach_khong_thay_tai_khoan_nguoi_dang(self):
        BaiViet.objects.create(tieu_de='A', noi_dung='a', nguoi_dang='nv.trung', ten_nguoi_dang='Trung')
        self.c.credentials()
        d = self.c.get('/api/baiviet/').json()[0]
        self.assertEqual(d['ten_nguoi_dang'], 'Trung')
        self.assertNotIn('nguoi_dang', d)
        self.assertEqual(self.c.get('/api/baiviet/nguoi-dang/').status_code, 403)

    def test_hen_gio_an_voi_cong_thong_tin(self):
        BaiViet.objects.create(tieu_de='Sắp đăng', noi_dung='a', ngay_dang=timezone.now() + timedelta(days=1))
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        self.assertEqual(self.c.get('/api/baiviet/').json(), [])
        d = self.as_('staff').get('/api/baiviet/?trang_thai=HEN_GIO').json()
        self.assertEqual([x['trang_thai'] for x in d], ['HEN_GIO'])

    def test_tim_kiem_khong_dau(self):
        BaiViet.objects.create(tieu_de='Quy chế đào tạo', noi_dung='<p>Chuẩn đầu ra tiếng Anh</p>')
        BaiViet.objects.create(tieu_de='Khác', noi_dung='z')
        self.c.credentials()
        for q in ('quy che', 'CHUẨN ĐẦU RA', 'tieng anh'):
            self.assertEqual([x['tieu_de'] for x in self.c.get('/api/baiviet/', {'search': q}).json()],
                             ['Quy chế đào tạo'], q)

    def test_limit_va_phan_trang(self):
        for i in range(5):
            BaiViet.objects.create(tieu_de=f'Bài {i}', noi_dung='x')
        self.c.credentials()
        self.assertEqual(len(self.c.get('/api/baiviet/?limit=2').json()), 2)
        d = self.c.get('/api/baiviet/?page=1&page_size=2&gon=1').json()
        self.assertEqual(d['count'], 5)
        self.assertNotIn('noi_dung', d['results'][0])

    def test_dem_luot_xem_chia_se_va_thong_ke(self):
        b = BaiViet.objects.create(tieu_de='A', noi_dung='a')
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        self.c.post(f'/api/baiviet/{b.id}/xem/')
        self.c.post(f'/api/baiviet/{b.id}/xem/')
        self.c.post(f'/api/baiviet/{b.id}/chia-se/', {'kenh': 'facebook'}, format='json')
        b.refresh_from_db()
        self.assertEqual((b.luot_xem, b.luot_chia_se), (2, 1))
        tk = ThongKeNgay.objects.get(bai_viet=b)
        self.assertEqual((tk.luot_xem, tk.luot_chia_se), (2, 1))
        self.assertEqual(LuotChiaSe.objects.get().kenh, 'facebook')
        d = self.as_('staff').get('/api/thong-ke/?ngay=7').json()
        self.assertEqual(d['ky']['xem'], 2)
        self.assertEqual(len(d['theo_ngay']), 7)
        self.assertEqual(d['top_trong_ky'][0]['xem'], 2)
        self.assertEqual(d['theo_kenh_chia_se'][0]['so'], 1)

    def test_thong_ke_theo_ky_va_khoang_tuy_chon(self):
        from datetime import date, timedelta
        from unittest import mock
        from .models import DanhMuc
        from .views import _cong_thang, gop_chuoi, khoang_thong_ke
        hom_nay = date(2026, 12, 8)
        self.assertEqual(khoang_thong_ke({'ky': '7n'}, hom_nay)[:2], (date(2026, 12, 2), hom_nay))
        self.assertEqual(khoang_thong_ke({'ky': '14n'}, hom_nay)[0], date(2026, 11, 25))
        self.assertEqual(khoang_thong_ke({'ky': '1t'}, hom_nay)[0], date(2026, 11, 9))
        self.assertEqual(khoang_thong_ke({'ky': '1q'}, hom_nay)[0], date(2026, 9, 9))
        self.assertEqual(khoang_thong_ke({'ky': '6t'}, hom_nay)[0], date(2026, 6, 9))
        self.assertEqual(khoang_thong_ke({'ky': '1nam'}, hom_nay)[:3], (date(2025, 12, 9), hom_nay, '1nam'))
        self.assertEqual(khoang_thong_ke({}, hom_nay)[2], '1t')                       # mặc định 1 tháng
        self.assertEqual(khoang_thong_ke({'ngay': '30'}, hom_nay)[0], date(2026, 11, 9))  # tương thích cũ
        self.assertEqual(_cong_thang(date(2026, 3, 31), -1), date(2026, 2, 28))
        tu, den, ma, ten = khoang_thong_ke({'tu_ngay': '2026-10-01', 'den_ngay': '2027-01-01'}, hom_nay)
        self.assertEqual((tu, den, ma), (date(2026, 10, 1), hom_nay, 'tuy_chon'))   # không vượt hôm nay
        chuoi = gop_chuoi({date(2026, 12, 7): {'xem': 2}, date(2026, 12, 8): {'xem': 3}},
                          date(2026, 11, 30), hom_nay, 'tuan')
        self.assertEqual([(c['nhan'], c['xem']) for c in chuoi], [('30/11–06/12', 0), ('07/12–08/12', 5)])

        b = BaiViet.objects.create(tieu_de='A', noi_dung='a', category=DanhMuc.objects.create(name='Thông báo', slug='tb'))
        today = timezone.localdate()
        for lui, xem in ((0, 3), (10, 5), (40, 7), (200, 11)):
            ThongKeNgay.objects.create(bai_viet=b, ngay=today - timedelta(days=lui), luot_xem=xem)
        api = self.as_('staff')
        d = api.get('/api/thong-ke/?ky=7n').json()
        self.assertEqual((d['ky_ma'], d['nhom'], len(d['chuoi']), d['ky']['xem']), ('7n', 'ngay', 7, 3))
        d = api.get('/api/thong-ke/?ky=14n').json()
        self.assertEqual((len(d['chuoi']), d['ky']['xem'], d['ky_truoc']['xem']), (14, 8, 0))
        d = api.get('/api/thong-ke/?ky=6t').json()
        self.assertEqual((d['nhom'], d['ky']['xem']), ('tuan', 15))                   # 200 ngày trước nằm ngoài 6 tháng
        self.assertEqual(sum(c['xem'] for c in d['chuoi']), 15)
        d = api.get('/api/thong-ke/?ky=1nam').json()
        self.assertEqual((d['nhom'], d['ky']['xem'], d['ten_ky']), ('thang', 26, '1 năm'))
        self.assertIn(len(d['chuoi']), (12, 13))
        d = api.get('/api/thong-ke/?ky=1nam&nhom=ngay').json()
        self.assertEqual(d['nhom'], 'ngay')
        tu = (today - timedelta(days=45)).isoformat()
        d = api.get(f'/api/thong-ke/?tu_ngay={tu}&den_ngay={(today - timedelta(days=5)).isoformat()}').json()
        self.assertEqual((d['ky_ma'], d['so_ngay'], d['ky']['xem']), ('tuy_chon', 41, 12))
        dm = d['theo_danh_muc'][0]
        self.assertEqual((dm['ten'], dm['xem_ky'], dm['xem']), ('Thông báo', 12, 0))   # tổng luot_xem của bài = 0
        self.assertEqual(api.get('/api/thong-ke/?tu_ngay=2026-12-31&den_ngay=2026-01-01').status_code, 400)
        self.assertEqual(api.get('/api/thong-ke/?tu_ngay=2020-01-01&den_ngay=2026-01-01').status_code, 400)
        self.assertEqual(api.get('/api/thong-ke/?tu_ngay=abc').status_code, 400)

    def test_thong_ke_khong_cong_khai(self):
        self.c.credentials()
        self.assertIn(self.c.get('/api/thong-ke/').status_code, (401, 403))
        self.c.credentials(HTTP_AUTHORIZATION=bearer('student'))
        self.assertIn(self.c.get('/api/thong-ke/').status_code, (401, 403))

    def test_anh_bia_tai_len_va_xoa(self):
        r = self.as_('staff').post('/api/baiviet/', {
            'tieu_de': 'Có ảnh', 'noi_dung': 'x', 'anh_bia': SimpleUploadedFile('bia.png', png_bytes(), 'image/png')},
            format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()['anh_hien_thi'].startswith('/media/cms/anh_bia/'))
        b = BaiViet.objects.get(pk=r.json()['id'])
        ten = b.anh_bia.name
        self.assertTrue(b.anh_bia.storage.exists(ten))
        r = self.as_('staff').patch(f'/api/baiviet/{b.id}/', {'xoa_anh_bia': True}, format='json')
        self.assertEqual(r.json()['anh_hien_thi'], '')
        self.assertFalse(b.anh_bia.storage.exists(ten))   # ảnh cũ được dọn

    def test_anh_bia_gia_mao_bi_chan(self):
        r = self.as_('staff').post('/api/baiviet/', {
            'tieu_de': 'X', 'noi_dung': 'x',
            'anh_bia': SimpleUploadedFile('a.png', b'<svg onload=alert(1)>', 'image/png')}, format='multipart')
        self.assertEqual(r.status_code, 400)

    def test_nhan_ban_thanh_ban_nhap(self):
        b = BaiViet.objects.create(tieu_de='Gốc', noi_dung='<p>n</p>')
        r = self.as_('staff', 'nv2').post(f'/api/baiviet/{b.id}/nhan-ban/')
        self.assertEqual(r.status_code, 201)
        self.assertFalse(r.json()['is_published'])
        self.assertEqual(r.json()['nguoi_dang'], 'nv2')

    def test_iframe_chi_nhan_nguon_video_tin_cay(self):
        b = BaiViet.objects.create(tieu_de='V', noi_dung=(
            '<iframe src="https://www.youtube.com/embed/abc"></iframe><iframe src="https://evil.example/x"></iframe>'))
        self.assertIn('youtube.com/embed/abc', b.noi_dung)
        self.assertNotIn('evil.example', b.noi_dung)


class TepDinhKemTests(_MediaTam):
    def setUp(self):
        super().setUp()
        self.bai = BaiViet.objects.create(tieu_de='Có tệp', noi_dung='x')

    def upload(self, *files, bai=None):
        return self.as_('staff').post('/api/tep/', {'bai_viet': (bai or self.bai).id, 'file': list(files)},
                                      format='multipart')

    def test_tai_len_nhieu_tep(self):
        r = self.upload(SimpleUploadedFile('Quy chế 2026.pdf', PDF, 'application/pdf'),
                        SimpleUploadedFile('mau.docx', b'PK\x03\x04' + b'0' * 50),
                        SimpleUploadedFile('ds.csv', 'mã,tên\n1,An\n'.encode()))
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(r.json()), 3)
        self.assertEqual(TepDinhKem.objects.filter(bai_viet=self.bai).count(), 3)
        t = TepDinhKem.objects.get(ten_goc='Quy chế 2026.pdf')
        self.assertTrue(t.la_pdf)
        self.assertEqual(t.nguoi_tai_len, 'canbo1')
        d = self.as_('staff').get(f'/api/baiviet/{self.bai.id}/').json()
        self.assertEqual(len(d['tep_dinh_kem']), 3)

    def test_mot_tep_sai_thi_khong_luu_tep_nao(self):
        r = self.upload(SimpleUploadedFile('ok.pdf', PDF), SimpleUploadedFile('virus.pdf', b'MZ\x90\x00'),
                        SimpleUploadedFile('trang.html', b'<script>alert(1)</script>'))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(r.json()['file']), 2)
        self.assertEqual(TepDinhKem.objects.count(), 0)

    def test_gioi_han_dung_luong(self):
        with override_settings(CMS_MAX_FILE_MB=1):
            r = self.upload(SimpleUploadedFile('lon.pdf', PDF + b'0' * (1024 * 1024 + 10)))
        self.assertEqual(r.status_code, 400)

    def test_tai_ve_dem_luot_va_ten_goc(self):
        self.upload(SimpleUploadedFile('Thông báo.pdf', PDF))
        t = TepDinhKem.objects.get()
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        r = self.c.get(f'/api/tep/{t.id}/tai/?dem=1&inline=1')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertIn("filename*=UTF-8''Th%C3%B4ng%20b%C3%A1o.pdf", r['Content-Disposition'])
        self.assertTrue(b''.join(r.streaming_content).startswith(b'%PDF'))
        t.refresh_from_db()
        self.assertEqual(t.luot_tai, 1)
        self.assertEqual(ThongKeNgay.objects.get(bai_viet=self.bai).luot_tai, 1)

    def test_tep_khong_phai_pdf_anh_buoc_tai_ve(self):
        self.upload(SimpleUploadedFile('a.txt', b'hello'))
        t = TepDinhKem.objects.get()
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        r = self.c.get(f'/api/tep/{t.id}/tai/?inline=1')
        self.assertEqual(r['Content-Type'], 'application/octet-stream')
        self.assertTrue(r['Content-Disposition'].startswith('attachment'))

    def test_tep_cua_ban_nhap_khong_lo_ra_ngoai(self):
        nhap = BaiViet.objects.create(tieu_de='Nháp', noi_dung='x', is_published=False)
        self.upload(SimpleUploadedFile('mat.pdf', PDF), bai=nhap)
        t = TepDinhKem.objects.get()
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        self.assertEqual(self.c.get(f'/api/tep/{t.id}/tai/').status_code, 404)
        self.c.credentials()
        self.assertIn(self.c.get(f'/api/tep/{t.id}/tai/').status_code, (401, 403))
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        self.assertEqual(self.c.delete(f'/api/tep/{t.id}/').status_code, 404)

    def test_xoa_tep_xoa_ca_file_tren_dia(self):
        self.upload(SimpleUploadedFile('x.pdf', PDF))
        t = TepDinhKem.objects.get()
        ten = t.file.name
        self.assertEqual(self.as_('staff').delete(f'/api/tep/{t.id}/').status_code, 204)
        self.assertFalse(t.file.storage.exists(ten))

    def test_xoa_bai_xoa_tep(self):
        self.upload(SimpleUploadedFile('x.pdf', PDF))
        ten = TepDinhKem.objects.get().file.name
        self.as_('staff').delete(f'/api/baiviet/{self.bai.id}/')
        self.assertFalse(TepDinhKem.objects.exists())
        from django.core.files.storage import default_storage
        self.assertFalse(default_storage.exists(ten))

    def test_cvht_chi_doc_khong_tai_len(self):
        self.c.credentials(HTTP_AUTHORIZATION=bearer('teacher'))
        r = self.c.post('/api/tep/', {'bai_viet': self.bai.id, 'file': SimpleUploadedFile('a.pdf', PDF)},
                        format='multipart')
        self.assertEqual(r.status_code, 403)

    def test_anh_trong_noi_dung(self):
        r = self.as_('staff').post('/api/anh-tai-len/', {'upload': SimpleUploadedFile('h.png', png_bytes())},
                                   format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()['url'].startswith('/media/cms/anh/'))
        self.assertEqual(AnhTaiLen.objects.count(), 1)

    def test_van_ban_nhieu_tep(self):
        vb = VanBanQuyChe.objects.create(tieu_de='Quy định CĐR', noi_dung='x')
        r = self.as_('staff').post('/api/tep/', {'van_ban': vb.id, 'file': [SimpleUploadedFile('a.pdf', PDF),
                                                                              SimpleUploadedFile('b.pdf', PDF)]},
                                   format='multipart')
        self.assertEqual(r.status_code, 201)
        self.c.credentials()
        d = self.c.get(f'/api/van-ban/?slug={vb.slug}').json()[0]
        self.assertEqual(len(d['tep_dinh_kem']), 2)
        self.assertNotIn('duong_dan', d['tep_dinh_kem'][0])


class TepThamChieuTests(_MediaTam):
    def test_chi_admin_hoac_dich_vu(self):
        self.c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        self.assertEqual(self.c.get('/api/he-thong/tep-tham-chieu/').status_code, 403)
        b = BaiViet.objects.create(tieu_de='A', noi_dung='a')
        self.as_('staff').post('/api/tep/', {'bai_viet': b.id, 'file': SimpleUploadedFile('a.pdf', PDF)},
                               format='multipart')
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        d = self.c.get('/api/he-thong/tep-tham-chieu/').json()
        self.assertEqual([x['nguon'] for x in d['tep']], ['cms.TepDinhKem.file'])


class SliderChuTrenAnhTests(TestCase):
    """Slider kiểu humg.edu.vn: ảnh /media/... tải lên qua Gateway + các dòng chữ, nút bấm trên ảnh."""

    def test_tao_slider_day_du_va_anh_duong_dan_tuong_doi(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        r = c.post('/api/slider/', {
            'tieu_de': 'Lớp ôn chuẩn đầu ra', 'hinh_anh': '/media/cms/anh/2026/12/banner.jpg', 'duong_dan': '/danh-sach-lop/',
            'dong_tren': 'Tuyển sinh', 'dong_duoi': 'Khai giảng 01/2027', 'mo_ta': 'Học online buổi tối',
            'nhan': 'Ngoại ngữ, Tin học', 'nut_chinh': 'Đăng ký', 'nut_phu': 'Lịch thi', 'duong_dan_phu': '/lich-thi/',
            'hien_chu': False, 'thu_tu': 1, 'is_active': True}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        d = c.get(f"/api/slider/{r.json()['id']}/").json()
        self.assertEqual(d['hinh_anh'], '/media/cms/anh/2026/12/banner.jpg')
        self.assertEqual((d['dong_tren'], d['nut_phu'], d['duong_dan_phu'], d['hien_chu']),
                         ('Tuyển sinh', 'Lịch thi', '/lich-thi/', False))

    def test_slider_cu_mac_dinh_hien_chu(self):
        from .models import Slider
        s = Slider.objects.create(tieu_de='Banner cũ', hinh_anh='https://example.com/a.jpg')
        self.assertTrue(s.hien_chu)
        self.assertEqual(s.dong_tren, '')
