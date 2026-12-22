"""
Kiểm thử Notification Service: gửi cảnh báo hàng loạt, yêu cầu hỗ trợ, phân quyền.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test notifications
"""
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from .models import CanhBao, YeuCauHoTro
from .warning_utils import create_warnings, render


def bearer(role='service'):
    t = AccessToken()
    t['user_id'] = 0
    t['role'] = role
    return f'Bearer {t}'


SV = {'id': 7, 'ma_sv': '2121050007', 'ho_ten': 'Lê Văn C', 'email_truong': 'c@student.humg.edu.vn',
      'lop': 'CNTT66A', 'khoa_hoc': 'K66', 'muc_do': 'HIGH', 'ly_do_nguy_co': ['Năm cuối chưa đạt chuẩn đầu ra'],
      'trang_thai_nn_label': 'Chưa thi', 'trang_thai_th_label': 'Đạt'}


@override_settings(WARNING_EMAIL_SYNC=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class CanhBaoTests(TestCase):
    def test_render_bien(self):
        out = render('Chào {ho_ten} ({ma_sv}) – {ly_do} – {bien_la}', SV)
        self.assertIn('Lê Văn C (2121050007)', out)
        self.assertIn('- Năm cuối chưa đạt chuẩn đầu ra', out)
        self.assertIn('{bien_la}', out)                          # biến không tồn tại giữ nguyên, không lỗi

    def test_tao_va_gui_email_khong_trung(self):
        r1 = create_warnings([SV], 'Nhắc {ma_sv}', 'Nội dung {ho_ten}', gui_email=True, dedupe_days=7)
        self.assertEqual(r1['created'], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, 'Nhắc 2121050007')
        cb = CanhBao.objects.get()
        self.assertTrue(cb.da_gui)
        r2 = create_warnings([SV], 'Nhắc', 'Lại', gui_email=True, dedupe_days=7)
        self.assertEqual((r2['created'], r2['skipped']), (0, 1))

    def test_api_gui_hang_loat_va_lich_su(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        r = c.post('/api/canhbao/gui-hang-loat/', {'students': [SV], 'tieu_de': 'T', 'noi_dung': 'N', 'gui_email': False}, format='json')
        self.assertEqual(r.status_code, 201)
        ls = c.get('/api/canhbao/lich-su/').json()
        self.assertEqual(ls[0]['tong'], 1)
        self.assertEqual(c.get('/api/canhbao/?sinh_vien_id=7').json()[0]['ma_sv'], '2121050007')

    def test_vai_tro_chi_doc_khong_gui_duoc(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=bearer('khoa'))
        r = c.post('/api/canhbao/gui-hang-loat/', {'students': [SV], 'noi_dung': 'N'}, format='json')
        self.assertEqual(r.status_code, 403)


class YeuCauTests(TestCase):
    def setUp(self):
        self.c = APIClient()
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))

    def test_vong_doi_yeu_cau(self):
        f = SimpleUploadedFile('ielts.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        r = self.c.post('/api/yeucau/', {'sinh_vien_id': 7, 'ma_sv': '2121050007', 'loai': 'CHUNG_CHI',
                                         'tieu_de': 'Duyệt IELTS', 'noi_dung': 'Em đã nộp', 'tep_dinh_kem': f}, format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        pk = r.json()['id']
        self.c.post(f'/api/yeucau/{pk}/phan-hoi/', {'noi_dung': 'Đã duyệt', 'nguoi_gui': 'cb'}, format='multipart')
        self.assertEqual(YeuCauHoTro.objects.get(pk=pk).trang_thai, 'DA_TRA_LOI')
        self.c.post(f'/api/yeucau/{pk}/phan-hoi/', {'noi_dung': 'Em hỏi thêm', 'la_sinh_vien': '1'}, format='multipart')
        self.assertEqual(YeuCauHoTro.objects.get(pk=pk).trang_thai, 'MOI')
        self.assertEqual(self.c.get(f'/api/yeucau/{pk}/tep/').status_code, 200)
        self.assertEqual(self.c.get('/api/yeucau/?sinh_vien_id=8').json(), [])

    def test_chan_tep_khong_hop_le(self):
        f = SimpleUploadedFile('virus.exe', b'MZ', content_type='application/octet-stream')
        r = self.c.post('/api/yeucau/', {'sinh_vien_id': 7, 'tieu_de': 'x', 'noi_dung': 'y', 'tep_dinh_kem': f}, format='multipart')
        self.assertEqual(r.status_code, 400)

    def test_khach_khong_doc_duoc(self):
        self.assertEqual(APIClient().get('/api/yeucau/').status_code, 401)


@override_settings(WARNING_EMAIL_SYNC=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SendWarningsCommandTests(TestCase):
    """Lệnh gửi cảnh báo định kỳ không được gửi khi Student Service báo thiếu nguồn dữ liệu (Exam / Certificate)."""

    def _chay(self, bulk):
        import io
        from unittest import mock
        from django.core.management import call_command

        def fake_get(url, params=None, headers=None, timeout=None):
            r = mock.Mock(status_code=200)
            r.json.return_value = ({'tu_dong_gui': True, 'tieu_de_email': 'CĐR', 'noi_dung_email': 'Chào {ho_ten}',
                                    'chu_ky_ngay': 7} if 'cau-hinh' in url else bulk)
            return r
        out, err = io.StringIO(), io.StringIO()
        with mock.patch('notifications.management.commands.send_warnings.requests.get', side_effect=fake_get):
            call_command('send_warnings', '--skip-email', stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_dung_khi_thieu_nguon_du_lieu(self):
        _, err = self._chay({'count': 1, 'results': [SV], 'canh_bao_nguon': ['Exam Service (kết quả thi, bảo lưu)']})
        self.assertIn('Dừng gửi cảnh báo', err)
        self.assertEqual(CanhBao.objects.count(), 0)

    def test_gui_binh_thuong_khi_du_nguon(self):
        out, _ = self._chay({'count': 1, 'results': [SV], 'canh_bao_nguon': []})
        self.assertIn('Đã tạo 1 cảnh báo', out)
        self.assertEqual(CanhBao.objects.count(), 1)
