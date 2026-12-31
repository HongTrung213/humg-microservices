"""Kiểm thử đăng ký nhận chứng nhận Tin học, Ngoại ngữ (thay form Google Forms).
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test certificates"""
from io import BytesIO

from django.test import TestCase
from openpyxl import load_workbook
from rest_framework.test import APIClient

from . import chungnhan as cn
from .models import CauHinhChungNhan, DangKyChungNhan as DK
from .tests import bearer

SV = {'ho_ten': 'Sinh Viên Demo Một', 'ngay_sinh': '2005-03-02', 'lop': 'DCCTKT70', 'khoa': 'K70', 'sdt': '0900000000',
      'email': 'demo1@example.edu.vn', 'sinh_vien_id': 31, 'can_cu_TIN_HOC': 'Kỳ kiểm tra Đợt III (72 điểm)',
      'can_cu_NGOAI_NGU': 'Chứng chỉ VSTEP B1'}
MA = '2591050001'


def api(role):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=bearer(role))
    return c


class TienIchTests(TestCase):
    def test_ky_va_du_kien_nhan(self):
        self.assertEqual(cn.ky_label('2026-12'), '12/2026')
        self.assertEqual(cn.du_kien_nhan('2026-12'), 'tuần đầu tháng 01/2027')
        self.assertEqual(cn.du_kien_nhan('2027-03'), 'tuần đầu tháng 04/2027')


class SinhVienTests(TestCase):
    def setUp(self):
        self.gw = api('service')

    def dang_ky(self, ma=MA, **kw):
        return self.gw.post(f'/api/chungnhan/sv/{ma}/dang-ky/', dict(SV, loai=['TIN_HOC', 'NGOAI_NGU'], **kw),
                            format='json')

    def test_dang_ky_ca_hai_tao_hai_ban_ghi_va_chan_trung(self):
        r = self.dang_ky()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIn('Dự kiến nhận tuần đầu tháng', r.json()['message'])
        ds = DK.objects.filter(ma_sv=MA).order_by('loai')
        self.assertEqual([x.loai for x in ds], ['NGOAI_NGU', 'TIN_HOC'])
        self.assertEqual(ds[1].can_cu, 'Kỳ kiểm tra Đợt III (72 điểm)')
        self.assertEqual(ds[0].ky, cn.ky_hien_tai())
        self.assertEqual(str(ds[0].ngay_sinh), '2005-03-02')
        r2 = self.gw.post(f'/api/chungnhan/sv/{MA}/dang-ky/', dict(SV, loai='TIN_HOC'), format='json')
        self.assertEqual(r2.status_code, 400)
        self.assertIn('đã đăng ký chứng nhận Tin học', r2.json()['detail'])
        tq = self.gw.get(f'/api/chungnhan/sv/{MA}/').json()
        self.assertEqual(len(tq['dang_ky']), 2)
        self.assertTrue(tq['cau_hinh']['mo_dang_ky'])

    def test_dong_dang_ky_thieu_sdt_thieu_loai(self):
        self.assertIn('số điện thoại', self.dang_ky(sdt='').json()['detail'])
        self.assertIn('Chọn loại', self.gw.post(f'/api/chungnhan/sv/{MA}/dang-ky/', dict(SV, loai=[]),
                                                format='json').json()['detail'])
        CauHinhChungNhan.objects.update_or_create(pk=1, defaults={'mo_dang_ky': False})
        self.assertIn('tạm dừng', self.dang_ky().json()['detail'])
        # Cán bộ vẫn nhập hộ được khi đã đóng Cổng
        r = api('staff').post('/api/chungnhan/them/', dict(SV, ma_sv=MA, loai='CA_HAI'), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(DK.objects.filter(ma_sv=MA, nguoi_tao='user_1').count(), 2)

    def test_huy_chi_khi_cho_xu_ly_va_dung_sinh_vien(self):
        self.dang_ky()
        th = DK.objects.get(ma_sv=MA, loai='TIN_HOC')
        nn = DK.objects.get(ma_sv=MA, loai='NGOAI_NGU')
        self.assertEqual(self.gw.post(f'/api/chungnhan/sv/2591059999/huy/{th.id}/').status_code, 400)
        self.assertEqual(self.gw.post(f'/api/chungnhan/sv/{MA}/huy/{th.id}/').status_code, 200)
        nn.trang_thai = 'DANG_LAM'
        nn.save()
        r = self.gw.post(f'/api/chungnhan/sv/{MA}/huy/{nn.id}/')
        self.assertIn('không hủy được', r.json()['detail'])
        # Đã hủy -> đăng ký lại được
        self.assertEqual(self.gw.post(f'/api/chungnhan/sv/{MA}/dang-ky/', dict(SV, loai='TIN_HOC'),
                                      format='json').status_code, 201)

    def test_phan_quyen(self):
        self.assertEqual(api('student').get(f'/api/chungnhan/sv/{MA}/').status_code, 403)
        self.assertEqual(api('staff').get(f'/api/chungnhan/sv/{MA}/').status_code, 403)   # chỉ Gateway
        self.assertEqual(api('teacher').get('/api/chungnhan/').status_code, 403)          # có ngày sinh, SĐT
        self.assertEqual(api('khoa').get('/api/chungnhan/xuat/').status_code, 403)
        self.assertEqual(APIClient().get('/api/chungnhan/').status_code, 401)


class CanBoTests(TestCase):
    def setUp(self):
        self.cb = api('staff')
        for i, ky in enumerate(('2026-11', '2026-12', '2026-12')):
            DK.objects.create(loai='TIN_HOC', ma_sv=f'259105000{i}', ho_ten=f'Demo {i}', ky=ky, sdt='0900000000')
        DK.objects.create(loai='NGOAI_NGU', ma_sv='2591050002', ho_ten='Demo 2', ky='2026-12', trang_thai='DA_CO')

    def doi(self, ids, tt, **kw):
        return self.cb.post('/api/chungnhan/trang-thai/', dict(ids=ids, trang_thai=tt, **kw), format='json')

    def test_danh_sach_loc_theo_thang_va_trang_thai(self):
        d = self.cb.get('/api/chungnhan/', {'ky': '2026-12', 'trang_thai': 'CHO_XU_LY'}).json()
        self.assertEqual(d['tong'], 2)
        self.assertEqual(d['dem'], {'CHO_XU_LY': 2, 'DA_CO': 1, 'ALL': 3})
        self.assertEqual([k['ky'] for k in d['cac_ky']], ['2026-12', '2026-11'])
        self.assertEqual(d['cac_ky'][0]['cho'], 2)
        self.assertEqual(self.cb.get('/api/chungnhan/', {'q': 'CN00004'}).json()['tong'], 1)
        self.assertEqual(self.cb.get('/api/chungnhan/dem/').json(), {'cho_xu_ly': 3, 'dang_lam': 0, 'da_co': 1})

    def test_chuyen_trang_thai_theo_quy_tac(self):
        a, b, c, d = DK.objects.order_by('id')
        r = self.doi([a.id, d.id], 'DA_NHAN', nguoi_nhan_ho='Nguyễn Văn A (ủy quyền)').json()
        self.assertEqual(r['ok'], 1)                                   # a còn Chờ xử lý -> bỏ qua
        self.assertIn('CN00001 (Chờ xử lý)', r['bo_qua'][0])
        d.refresh_from_db()
        self.assertEqual((d.trang_thai, d.nguoi_nhan_ho, d.nguoi_xu_ly), ('DA_NHAN', 'Nguyễn Văn A (ủy quyền)', 'user_1'))
        self.assertIsNotNone(d.ngay_nhan)
        self.assertIn('Nhập lý do', self.doi([b.id], 'TU_CHOI').json()['detail'])
        self.doi([b.id], 'TU_CHOI', ly_do='Chưa đạt CĐR Tin học')
        b.refresh_from_db()
        self.assertEqual((b.trang_thai, b.ly_do), ('TU_CHOI', 'Chưa đạt CĐR Tin học'))
        self.doi([b.id], 'CHO_XU_LY')                                  # mở lại -> bỏ lý do cũ
        b.refresh_from_db()
        self.assertEqual((b.trang_thai, b.ly_do), ('CHO_XU_LY', ''))
        # Đã có đăng ký khác cùng loại còn hiệu lực -> không mở lại bản đã hủy
        cu = DK.objects.create(loai='TIN_HOC', ma_sv=c.ma_sv, ho_ten='Demo', ky='2026-10', trang_thai='HUY', ly_do='x')
        self.assertIn('đã có đăng ký khác', self.doi([cu.id], 'CHO_XU_LY').json()['bo_qua'][0])

    def test_ap_dung_cho_ca_thang_dang_loc(self):
        r = self.cb.post('/api/chungnhan/trang-thai/', {'tat_ca': '1', 'ky': '2026-12', 'trang_thai_loc': 'CHO_XU_LY',
                                                         'trang_thai': 'DANG_LAM'}, format='json').json()
        self.assertEqual(r['ok'], 2)
        self.assertEqual(DK.objects.filter(trang_thai='DANG_LAM').count(), 2)
        self.assertEqual(DK.objects.get(ky='2026-11').trang_thai, 'CHO_XU_LY')

    def test_xuat_excel_va_cau_hinh(self):
        r = self.cb.get('/api/chungnhan/xuat/', {'ky': '2026-12'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('DangKyChungNhan_2026-12.xlsx', r['Content-Disposition'])
        ws = load_workbook(BytesIO(r.content)).active
        self.assertEqual(ws['C1'].value, 'MSSV')
        self.assertEqual(ws['R1'].value, 'Ký nhận')
        self.assertEqual(ws.max_row, 4)
        self.assertEqual(ws['L2'].value, '12/2026')
        r = self.cb.patch('/api/chungnhan/cau-hinh/', {'mo_dang_ky': '0', 'link_uy_quyen': 'ftp://x'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.cb.patch('/api/chungnhan/cau-hinh/', {'mo_dang_ky': '0', 'huong_dan': 'Nhận tại phòng C403.',
                                                       'link_uy_quyen': 'https://cfi.humg.edu.vn/mau'}, format='json')
        self.assertEqual(r.status_code, 200)
        ch = CauHinhChungNhan.lay()
        self.assertEqual((ch.mo_dang_ky, ch.huong_dan, ch.nguoi_cap_nhat), (False, 'Nhận tại phòng C403.', 'user_1'))


class CauHoiDangKyTests(TestCase):
    """Câu hỏi bổ sung: nhận chứng nhận trực tiếp hay nhờ người nhận hộ (câu phụ chỉ hỏi khi nhờ nhận hộ)."""

    def setUp(self):
        self.gw, self.cb = api('service'), api('staff')
        r = self.cb.patch('/api/chungnhan/cau-hinh/', {'cau_hoi': [
            {'ma': 'q1', 'nhan': 'Bạn nhận chứng nhận thế nào?', 'kieu': 'mot', 'bat_buoc': True,
             'lua_chon': ['Tự nhận tại Trung tâm', 'Nhờ người nhận hộ (mang giấy ủy quyền)']},
            {'nhan': 'Họ tên người nhận hộ', 'kieu': 'ngan', 'bat_buoc': True,
             'hien_khi': {'ma': 'q1', 'gia_tri': 'Nhờ người nhận hộ (mang giấy ủy quyền)'}}]}, format='json')
        self.assertEqual(r.status_code, 200, r.content)

    def test_cau_phu_va_xuat(self):
        url = f'/api/chungnhan/sv/{MA}/dang-ky/'
        r = self.gw.post(url, dict(SV, loai=['TIN_HOC'], tra_loi={'q1': 'Nhờ người nhận hộ (mang giấy ủy quyền)'}),
                         format='json')
        self.assertIn('Họ tên người nhận hộ', r.json()['detail'])
        r = self.gw.post(url, dict(SV, loai=['TIN_HOC'], tra_loi={'q1': 'Nhờ người nhận hộ (mang giấy ủy quyền)',
                                                                  'q2': 'Nguyễn Văn B'}), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(DK.objects.get(ma_sv=MA).tra_loi[1]['gia_tri'], 'Nguyễn Văn B')
        ws = load_workbook(BytesIO(self.cb.get('/api/chungnhan/xuat/').content)).active
        self.assertEqual([c.value for c in ws[1]][-2:], ['Bạn nhận chứng nhận thế nào?', 'Họ tên người nhận hộ'])
        x = self.cb.get('/api/chungnhan/').json()
        rows = x['rows'] if isinstance(x, dict) else x
        self.assertEqual(rows[0]['tra_loi'][1]['gia_tri'], 'Nguyễn Văn B')
