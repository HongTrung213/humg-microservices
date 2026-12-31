"""Kiểm thử đăng ký dự thi CĐR: mở đăng ký theo đợt, mã VietQR, đối chiếu sao kê / báo có, hoàn lệ phí.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test exams"""
import os
from datetime import date, timedelta
from io import BytesIO
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from . import dangkythi as dkt
from .models import CauHinhLePhi, DangKyThi as DK, DotThi, GiaoDichLePhi
from .tests import bearer

MA = '2591050001'
SV = {'ho_ten': 'Sinh Viên Demo Một', 'ngay_sinh': '2005-03-02', 'lop': 'DCCTKT70', 'khoa': 'K70', 'sdt': '0900000000',
      'email': 'demo1@example.edu.vn', 'sinh_vien_id': 31}


def api(role):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=bearer(role))
    return c


def tao_dot(ma='DEMO-TH-1', loai='CDR_TH', mo=True, le_phi=300000, han=None, **kw):
    hom_nay = timezone.localdate()
    return DotThi.objects.create(ma_dot=ma, ten_dot=f'DEMO {ma}', ngay_bat_dau=hom_nay + timedelta(days=20),
                                 ngay_ket_thuc=hom_nay + timedelta(days=21), loai=loai, mo_dang_ky=mo, le_phi=le_phi,
                                 han_dang_ky=han, **kw)


def file_xlsx(rows, ten='saoke.xlsx'):
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    b = BytesIO()
    wb.save(b)
    return SimpleUploadedFile(ten, b.getvalue())


class VietQRTests(TestCase):
    def test_crc_va_cau_truc(self):
        self.assertEqual(dkt._crc16(b'123456789'), 0x29B1)                 # giá trị kiểm tra CRC-16/CCITT-FALSE
        s = dkt.vietqr('970418', '1234567890', 300000, 'DT00012 2591050001')
        self.assertTrue(s.startswith('000201010212'))
        self.assertIn('0010A000000727', s)
        self.assertIn('0006970418', s)
        self.assertIn('01101234567890', s)
        self.assertIn('0208QRIBFTTA', s)
        self.assertIn('5406300000', s)
        self.assertIn('0818DT00012 2591050001', s)
        self.assertEqual(s[-8:-4], '6304')
        self.assertEqual(s[-4:], f'{dkt._crc16(s[:-4].encode()):04X}')

    def test_doc_so_tien(self):
        for v in ('1.635.300', '1,635,300', '1635300.00', 1635300.0, '1.635.300,00', '1 635 300 VND'):
            self.assertEqual(dkt._so_tien(v), 1635300, v)
        self.assertEqual(dkt._so_tien('-50.000'), 0)


class SinhVienTests(TestCase):
    def setUp(self):
        self.gw = api('service')
        self.dot = tao_dot()

    def dang_ky(self, dot=None, **kw):
        return self.gw.post(f'/api/dangkythi/sv/{MA}/dang-ky/{(dot or self.dot).id}/', dict(SV, **kw), format='json')

    def test_dang_ky_va_qr_khi_co_tai_khoan(self):
        r = self.dang_ky()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIn('mã đăng ký DT', r.json()['message'])
        tq = self.gw.get(f'/api/dangkythi/sv/{MA}/').json()
        self.assertEqual(tq['dang_ky'][0]['qr'], '')                      # chưa nhập tài khoản -> chưa có QR
        self.assertFalse(tq['tai_khoan']['du'])
        CauHinhLePhi.objects.update_or_create(pk=1, defaults={'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567890',
                                                              'ten_tai_khoan': 'DEMO'})
        tq = self.gw.get(f'/api/dangkythi/sv/{MA}/').json()
        x = tq['dang_ky'][0]
        nd = f'{MA}.Sinh Vien Demo Mot.0900000000.MS02'                 # đúng cú pháp form: MSSV.Hoten.SĐT.MS0x
        self.assertEqual(x['noi_dung_ck'], nd)
        self.assertIn(f'08{len(nd)}{nd}', x['qr'])
        self.assertIn('5406300000', x['qr'])
        self.assertEqual((x['ma_le_phi'], x['so_tien_phai_nop']), ('MS02', 300000))
        self.assertEqual(tq['dot_mo'][0]['le_phi_text'], '300.000 đồng')
        self.assertEqual(tq['tai_khoan']['ngan_hang'], 'BIDV')

    def test_chan_trung_dong_het_han_va_dot_khac_cung_mon(self):
        self.dang_ky()
        self.assertIn('đã đăng ký đợt này', self.dang_ky().json()['detail'])
        dot2 = tao_dot('DEMO-TH-2')
        self.assertIn('đang có đăng ký CĐR Công nghệ thông tin', self.dang_ky(dot2).json()['detail'])
        dot_nn = tao_dot('DEMO-NN-1', loai='CDR_NN')
        self.assertEqual(self.dang_ky(dot_nn).status_code, 201)             # môn khác thì được
        dong = tao_dot('DEMO-NN-2', loai='CDR_NN', mo=False)
        self.assertIn('không còn nhận', self.dang_ky(dong).json()['detail'])
        het = tao_dot('DEMO-TH-3', han=timezone.now() - timedelta(hours=1))
        self.assertIn('không còn nhận', self.gw.post(f'/api/dangkythi/sv/2591050009/dang-ky/{het.id}/', SV,
                                                     format='json').json()['detail'])
        tdnn = DotThi.objects.create(ma_dot='DEMO-TD', ten_dot='TĐNN', ngay_bat_dau=date.today(),
                                     ngay_ket_thuc=date.today(), loai='TDNN', mo_dang_ky=True)
        self.assertIn('Chỉ đợt kiểm tra CĐR', self.dang_ky(tdnn).json()['detail'])
        self.assertIn('số điện thoại', self.dang_ky(dot_nn, sdt='').json()['detail'])

    def test_huy_chua_nop_va_hoan_tien_khi_da_nop(self):
        self.dang_ky()
        x = DK.objects.get(ma_sv=MA)
        self.assertEqual(self.gw.post(f'/api/dangkythi/sv/{MA}/huy/{x.id}/').status_code, 200)
        x.refresh_from_db()
        self.assertEqual(x.trang_thai, 'HUY')
        self.dang_ky()
        y = DK.objects.get(ma_sv=MA, trang_thai='DA_DANG_KY')
        dkt.doi_trang_thai(DK.objects.filter(pk=y.pk), 'DA_DOI_SOAT', 'nv1')
        r = self.gw.post(f'/api/dangkythi/sv/{MA}/huy/{y.id}/')
        self.assertIn('hoàn về tài khoản bạn đã chuyển', r.json()['message'])
        y.refresh_from_db()
        self.assertEqual((y.trang_thai, y.so_tien_da_nop), ('CHO_HOAN_TIEN', 300000))
        self.assertIsNotNone(y.ngay_yeu_cau_hoan)
        # Quá hạn hoàn tiền -> không tự hủy được
        self.dot.han_hoan_tien = timezone.now() - timedelta(minutes=1)
        self.dot.save()
        z = DK.objects.create(dot=self.dot, ma_sv='2591050003', ho_ten='Demo Ba', trang_thai='DA_DOI_SOAT')
        self.assertIn('quá hạn', self.gw.post(f'/api/dangkythi/sv/2591050003/huy/{z.id}/').json()['detail'])
        self.assertFalse(dkt.dang_ky_dict(z, kem_dot=True)['hoan_duoc'])

    def test_phan_quyen(self):
        self.assertEqual(api('staff').get(f'/api/dangkythi/sv/{MA}/').status_code, 403)
        self.assertEqual(api('student').get(f'/api/dangkythi/sv/{MA}/').status_code, 403)
        self.assertEqual(api('teacher').get('/api/dangkythi/dot/').status_code, 403)
        self.assertEqual(APIClient().get(f'/api/dangkythi/dot/{self.dot.id}/').status_code, 401)


class CanBoTests(TestCase):
    def setUp(self):
        self.cb = api('staff')
        self.dot = tao_dot()
        self.a = DK.objects.create(dot=self.dot, ma_sv=MA, ho_ten='Demo Một', lop='DCCTKT70')
        self.b = DK.objects.create(dot=self.dot, ma_sv='2591050002', ho_ten='Demo Hai')

    def doi(self, ids, tt, **kw):
        return self.cb.post('/api/dangkythi/trang-thai/', dict(ids=ids, trang_thai=tt, **kw), format='json').json()

    def test_cau_hinh_tai_khoan_va_dot(self):
        r = self.cb.patch('/api/dangkythi/tai-khoan/', {'ngan_hang_bin': '999999', 'so_tai_khoan': '1'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.cb.patch('/api/dangkythi/tai-khoan/', {'ngan_hang_bin': '970418', 'so_tai_khoan': '12 3456 7890',
                                                         'ten_tai_khoan': 'truong demo'}, format='json')
        self.assertEqual(r.json()['so_tai_khoan'], '1234567890')
        self.assertEqual(r.json()['ten_tai_khoan'], 'TRUONG DEMO')
        r = self.cb.patch(f'/api/dangkythi/dot/{self.dot.id}/cau-hinh/', {
            'mo_dang_ky': '1', 'han_dang_ky': '2027-01-10T17:00', 'han_hoan_tien': '2027-01-12', 'le_phi': '350.000',
            'huong_dan_nop_tien': 'Quét mã QR.'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.dot.refresh_from_db()
        self.assertEqual((self.dot.le_phi, self.dot.huong_dan_nop_tien), (350000, 'Quét mã QR.'))
        self.assertEqual(timezone.localtime(self.dot.han_hoan_tien).strftime('%d/%m %H:%M'), '12/01 23:59')
        d = self.cb.get('/api/dangkythi/dot/').json()
        self.assertEqual(d['dot'][0]['dem'], {'DA_DANG_KY': 2})
        ds = self.cb.get(f'/api/dangkythi/dot/{self.dot.id}/', {'q': 'Hai'}).json()
        self.assertEqual((ds['tong'], ds['dot']['dem']['ALL']), (1, 2))

    def test_xac_nhan_hoan_tien_va_huy(self):
        r = self.doi([self.a.id, self.b.id], 'DA_DOI_SOAT')
        self.assertEqual(r['ok'], 2)
        self.a.refresh_from_db()
        self.assertEqual((self.a.so_tien_da_nop, self.a.nguoi_doi_soat), (300000, 'user_1'))
        r = self.doi([self.a.id], 'DA_HOAN_TIEN')
        self.assertEqual(r['ok'], 0)                                        # phải qua Chờ hoàn lệ phí
        self.doi([self.a.id], 'CHO_HOAN_TIEN', ly_do='Ốm, có giấy')
        self.doi([self.a.id], 'DA_HOAN_TIEN', so_tien_hoan='270.000')
        self.a.refresh_from_db()
        self.assertEqual((self.a.trang_thai, self.a.so_tien_hoan, self.a.nguoi_hoan), ('DA_HOAN_TIEN', 270000, 'user_1'))
        self.assertIn('Nhập lý do', self.cb.post('/api/dangkythi/trang-thai/', {'ids': [self.b.id], 'trang_thai': 'HUY'},
                                                 format='json').json()['detail'])
        self.doi([self.b.id], 'HUY', ly_do='Vắng, không hoàn')              # đã nộp mà hủy ở đây = không hoàn
        self.b.refresh_from_db()
        self.assertEqual(self.b.trang_thai, 'HUY')
        x = self.cb.get('/api/dangkythi/hoan-tien/xuat/', {'trang_thai': 'DA_HOAN_TIEN'})
        ws = load_workbook(BytesIO(x.content)).active
        self.assertEqual((ws['B2'].value, ws['K2'].value), (self.a.ma_dang_ky, 270000))

    def test_ap_dung_ca_bo_loc_va_nhap_ho(self):
        r = self.cb.post('/api/dangkythi/trang-thai/', {'tat_ca': '1', 'dot_id': self.dot.id, 'trang_thai_loc': 'DA_DANG_KY',
                                                         'trang_thai': 'HUY', 'ly_do': 'Hết hạn, chưa nộp'}, format='json')
        self.assertEqual(r.json()['ok'], 2)
        self.dot.mo_dang_ky = False
        self.dot.save()
        r = self.cb.post(f'/api/dangkythi/dot/{self.dot.id}/them/', dict(SV, ma_sv=MA), format='json')
        self.assertEqual(r.status_code, 201, r.content)                     # nhập hộ được cả khi đã đóng
        self.assertEqual(DK.objects.get(pk=r.json()['id']).nguoi_tao, 'user_1')

    def test_doi_soat_sao_ke(self):
        CauHinhLePhi.objects.update_or_create(pk=1, defaults={'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567890'})
        c = DK.objects.create(dot=self.dot, ma_sv='2591050003', ho_ten='Demo Ba')
        rows = [['NGÂN HÀNG DEMO – SAO KÊ TÀI KHOẢN'], [],
                ['STT', 'Ngày giao dịch', 'Số tham chiếu', 'Số tiền ghi nợ', 'Số tiền ghi có', 'Nội dung'],
                [1, '20/12/2026', 'FT001', None, '300.000', f'{self.a.ma_dang_ky}{MA} chuyen tien'],      # mất dấu cách
                [2, '20/12/2026', 'FT002', None, 200000, f'{self.b.ma_dang_ky} 2591050002'],               # thiếu tiền
                [3, '20/12/2026', 'FT003', None, 300000, 'NOP HOC PHI HK2 2591059999'],                     # không liên quan
                [4, '20/12/2026', 'FT004', '50.000', None, 'phi dich vu'],                                  # tiền ra
                [5, '21/12/2026', 'FT005', None, 300000, 'Demo Ba 2591050003 nop le phi thi'],               # theo MSSV
                [6, '21/12/2026', 'FT005', None, 300000, 'Demo Ba 2591050003 nop le phi thi']]               # trùng dòng
        r = self.cb.post('/api/dangkythi/sao-ke/xem-truoc/', {'file': file_xlsx(rows)}, format='multipart')
        self.assertEqual(r.status_code, 200, r.content)
        kq = r.json()
        self.assertEqual(kq['tong'], 5)
        self.assertEqual(kq['dem'], {'KHOP': 2, 'THIEU_TIEN': 1, 'DA_NOP': 0, 'TRUNG': 1, 'KHONG_KHOP': 1})
        self.assertIn('Số tiền = cột E', kq['cot'])
        self.assertNotIn('HOC PHI', str(kq['items']))                     # giao dịch không liên quan không hiện
        self.assertEqual(len(kq['giao_dich']), 3)
        r = self.cb.post('/api/dangkythi/sao-ke/xac-nhan/', {'giao_dich': kq['giao_dich']}, format='json').json()
        self.assertEqual(r['dem']['KHOP'], 2)
        self.a.refresh_from_db(); self.b.refresh_from_db(); c.refresh_from_db()
        self.assertEqual((self.a.trang_thai, self.a.ma_giao_dich, self.a.so_tien_da_nop), ('DA_DOI_SOAT', 'FT001', 300000))
        self.assertEqual((self.b.trang_thai, c.trang_thai), ('DA_DANG_KY', 'DA_DOI_SOAT'))
        self.assertEqual(GiaoDichLePhi.objects.get(ma_giao_dich='FT002').ket_qua, 'THIEU_TIEN')
        self.assertFalse(GiaoDichLePhi.objects.filter(ma_giao_dich='FT003').exists())
        r = self.cb.post('/api/dangkythi/sao-ke/xac-nhan/', {'giao_dich': kq['giao_dich']}, format='json').json()
        self.assertEqual((r['dem']['TRUNG'], r['dem']['KHOP']), (3, 0))      # tải lại cùng sao kê không ghi hai lần

    def test_sao_ke_khong_tieu_de(self):
        rows = [[None] * 6] + [[f'FT9{i:03d}', date(2026, 12, 20), 'NGUYEN VAN A', 912345678 + i, f'{self.a.ma_dang_ky} {MA}'
                                if i == 0 else f'NOP LE PHI THI CDR SV 25910599{i:02d}', '300,000'] for i in range(8)]
        kq = self.cb.post('/api/dangkythi/sao-ke/xem-truoc/', {'file': file_xlsx(rows)}, format='multipart').json()
        self.assertIn('tự nhận diện: Số tiền = cột F, Nội dung = cột E, Mã giao dịch = cột A, Ngày = cột B', kq['cot'])
        self.assertEqual((kq['tong'], kq['dem']['KHOP']), (8, 1))

    def test_file_danh_x_va_danh_sach_du_thi(self):
        x = self.cb.get(f'/api/dangkythi/dot/{self.dot.id}/xuat-doi-soat/')
        ws = load_workbook(BytesIO(x.content)).active
        self.assertEqual((ws['K1'].value, ws['L1'].value, ws['M1'].value, ws['P1'].value),
                         ('Hình thức', 'Mã lệ phí', 'Phải nộp', 'Đã đối soát'))
        self.assertEqual((ws['L2'].value, ws['M2'].value), ('MS02', 300000))
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        rows[1][15] = 'x'
        r = self.cb.post(f'/api/dangkythi/dot/{self.dot.id}/doi-soat/xem-truoc/', {'file': file_xlsx(rows, 'a.xlsx')},
                         format='multipart').json()
        self.assertEqual(r['dem']['se_doi_soat'], 1)
        self.doi(r['ids'], 'DA_DOI_SOAT')
        y = self.cb.get(f'/api/dangkythi/dot/{self.dot.id}/xuat-du-thi/')
        ws = load_workbook(BytesIO(y.content)).active
        self.assertEqual(ws.max_row, 2)
        self.assertEqual(ws['A1'].value, 'STT')

    def test_bao_co_ngan_hang(self):
        c = APIClient()
        self.assertEqual(c.post('/api/dangkythi/bao-co/', {}, format='json').status_code, 404)   # chưa bật
        with mock.patch.dict(os.environ, {'BAO_CO_SECRET': 'k-demo'}):
            self.assertEqual(c.post('/api/dangkythi/bao-co/', {}, format='json', HTTP_X_BAO_CO_KEY='sai').status_code, 403)
            r = c.post('/api/dangkythi/bao-co/', {'ma_giao_dich': 'API01', 'so_tien': 300000,
                                                  'noi_dung': f'{self.b.ma_dang_ky} 2591050002'},
                       format='json', HTTP_X_BAO_CO_KEY='k-demo')
            self.assertEqual(r.json(), {'ket_qua': 'KHOP', 'ma_dang_ky': self.b.ma_dang_ky})
            r = c.post('/api/dangkythi/bao-co/', {'ma_giao_dich': 'API01', 'so_tien': 300000, 'noi_dung': 'x'},
                       format='json', HTTP_X_BAO_CO_KEY='k-demo')
            self.assertEqual(r.json()['ket_qua'], 'TRUNG')
        self.b.refresh_from_db()
        self.assertEqual((self.b.trang_thai, self.b.nguoi_doi_soat), ('DA_DOI_SOAT', 'Báo có ngân hàng'))

    def test_khong_xoa_dot_da_co_dang_ky(self):
        r = api('staff').delete(f'/api/dotthi/{self.dot.id}/')
        self.assertEqual(r.status_code, 400)
        self.assertIn('không xóa được', r.json()['detail'])
        # cán bộ thêm ?xoa_dang_ky=1 vẫn bị chặn; chỉ lệnh nội bộ (vai trò service, vd. xoá dữ liệu demo) mới xoá được
        r = api('staff').delete(f'/api/dotthi/{self.dot.id}/?xoa_dang_ky=1')
        self.assertEqual(r.status_code, 400)
        self.assertTrue(DotThi.objects.filter(pk=self.dot.id).exists())
        r = api('service').delete(f'/api/dotthi/{self.dot.id}/?xoa_dang_ky=1')
        self.assertEqual(r.status_code, 204)
        self.assertFalse(DotThi.objects.filter(pk=self.dot.id).exists())


class HinhThucVaNoiDungTests(TestCase):
    """Theo form đăng ký: thi đủ (MS01, MS02) / bảo lưu một phần (MS03, MS04) – lệ phí và nội dung chuyển khoản."""

    def setUp(self):
        self.gw, self.cb = api('service'), api('staff')
        CauHinhLePhi.objects.update_or_create(pk=1, defaults={'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567890'})
        hom_nay = timezone.localdate()
        self.cu = DotThi.objects.create(ma_dot='DEMO-NN-CU', ten_dot='Đợt I năm học 2025-2026', loai='CDR_NN',
                                        ngay_bat_dau=hom_nay - timedelta(days=300), ngay_ket_thuc=hom_nay - timedelta(days=299))
        DotThi.objects.create(ma_dot='DEMO-NN-XA', ten_dot='Đợt cũ hơn 24 tháng', loai='CDR_NN',
                              ngay_bat_dau=hom_nay - timedelta(days=900), ngay_ket_thuc=hom_nay - timedelta(days=899))
        self.nn = tao_dot('DEMO-NN-1', loai='CDR_NN', le_phi=250000, le_phi_bao_luu=150000)
        self.th = tao_dot('DEMO-TH-1', loai='CDR_TH', le_phi=250000)

    def dang_ky(self, dot, ma=MA, **kw):
        return self.gw.post(f'/api/dangkythi/sv/{ma}/dang-ky/{dot.id}/', dict(SV, **kw), format='json')

    def test_dien_mau_va_kiem_tra_cu_phap(self):
        self.assertEqual(dkt.dien_mau(dkt.MAU_MAC_DINH, '2121060001', 'Nguyễn Văn Ánh-Đức', '034 245 3637', 'MS01'),
                         '2121060001.Nguyen Van Anh Duc.0342453637.MS01')
        self.assertEqual(dkt.dien_mau(dkt.MAU_MAC_DINH, '2121060001', 'Lê A', '', 'MS02'), '2121060001.Le A.MS02')
        self.assertEqual(dkt.dien_mau('{MSSV} {HOTEN} {SDT} {MA}', '2121060001', 'Lê A', '0342453637', 'MS03'),
                         '2121060001 Le A 0342453637 MS03')
        self.assertEqual(dkt.dien_mau('LPT {MADK} {MSSV}', '2121060001', 'x', '', 'MS01', 'DT00007'),
                         'LPT DT00007 2121060001')
        self.assertEqual(dkt.dien_mau('{MSSV}.{SDT}.LPT{MA}', '2121060001', 'x', '', 'MS01'), '2121060001.LPTMS01')
        for sai in ('{HOTEN}.{MA}', '{MSSV}.{TEN}', '{MSSV}#{MA}'):
            with self.assertRaises(dkt.DangKyThiError):
                dkt.kiem_mau(sai)
        r = self.cb.patch('/api/dangkythi/tai-khoan/', {'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567890',
                                                         'mau_noi_dung': '{MSSV} {HOTEN} {SDT} {MA}'}, format='json')
        self.assertEqual(r.json()['mau_vi_du'], '2121060001 Nguyen Van A 0342453637 MS01')
        self.assertIn('phải có {MSSV}', self.cb.patch('/api/dangkythi/tai-khoan/', {'mau_noi_dung': '{HOTEN}'},
                                                      format='json').json()['detail'])

    def test_bao_luu_lep_phi_dong_va_qr(self):
        tq = self.gw.get(f'/api/dangkythi/sv/{MA}/').json()
        nn = next(d for d in tq['dot_mo'] if d['id'] == self.nn.id)
        self.assertEqual(nn['cac_dot_bao_luu'], ['Đợt I năm học 2025-2026'])            # chỉ đợt trong 24 tháng
        self.assertEqual((nn['ma_toan_phan'], nn['ma_bao_luu'], nn['le_phi_bao_luu_text']),
                         ('MS01', 'MS03', '150.000 đồng'))
        self.assertIn('Chọn phần', self.dang_ky(self.nn, hinh_thuc='BAO_LUU').json()['detail'])
        self.assertIn('không có trong danh sách', self.dang_ky(
            self.nn, hinh_thuc='BAO_LUU', phan_bao_luu='NDV', dot_bao_luu='Đợt cũ hơn 24 tháng').json()['detail'])
        self.assertIn('không nhận đăng ký thi bảo lưu', self.dang_ky(
            self.th, hinh_thuc='BAO_LUU', phan_bao_luu='TN', dot_bao_luu='x').json()['detail'])
        r = self.dang_ky(self.nn, hinh_thuc='BAO_LUU', phan_bao_luu='NDV', dot_bao_luu='Đợt I năm học 2025-2026')
        self.assertEqual(r.status_code, 201, r.content)
        x = next(d for d in self.gw.get(f'/api/dangkythi/sv/{MA}/').json()['dang_ky'] if d['dot_id'] == self.nn.id)
        self.assertEqual((x['ma_le_phi'], x['so_tien_phai_nop_text'], x['phan_du_thi']),
                         ('MS03', '150.000 đồng', 'Phần 2: Nói'))
        self.assertEqual(x['noi_dung_ck'], f'{MA}.Sinh Vien Demo Mot.0900000000.MS03')
        self.assertIn('5406150000', x['qr'])
        self.assertIn(f'{MA}.Sinh Vien Demo Mot.0900000000.MS03', x['qr'])

    def test_doi_chieu_theo_mssv_ma_ms_va_so_tien(self):
        self.dang_ky(self.nn, hinh_thuc='BAO_LUU', phan_bao_luu='NOI', dot_bao_luu='Đợt I năm học 2025-2026')
        self.dang_ky(self.th)                                              # cùng MSSV, chờ nộp cả hai môn
        self.dang_ky(self.nn, ma='2591050002')
        a = DK.objects.get(ma_sv=MA, dot=self.nn)
        b = DK.objects.get(ma_sv=MA, dot=self.th)
        c = DK.objects.get(ma_sv='2591050002')
        self.assertEqual(dkt.tim_dang_ky(f'MBVCB.123.{MA}.Sinh Vien Demo Mot.0900000000.MS02.CT tu 9'), b)
        self.assertEqual(dkt.tim_dang_ky(f'{MA} SINH VIEN DEMO MOT 0900000000 MS03'), a)
        self.assertEqual(dkt.tim_dang_ky(f'{MA}.Sinh Vien Demo Mot.09'), None)    # bị cắt mất mã MS, không đoán
        self.assertEqual(dkt.tim_dang_ky(f'{MA}.Sinh Vien Demo Mot.09', 150000), a)  # ... trừ khi số tiền chỉ ra
        rows = [['Số tham chiếu', 'Ghi có', 'Mô tả'],
                ['FT1', 150000, f'{MA}.Sinh Vien Demo Mot.0900000000.MS03'],      # bảo lưu: 150.000 là đủ
                ['FT2', 150000, '2591050002.Sinh Vien Demo Mot.0900000000.MS03'],  # thi đủ mà nộp mức bảo lưu
                ['FT3', 250000, f'{MA}.Sinh Vien Demo Mot.09']]                    # cắt mất mã, nhiều đăng ký
        kq = self.cb.post('/api/dangkythi/sao-ke/xem-truoc/', {'file': file_xlsx(rows)}, format='multipart').json()
        self.assertEqual((kq['dem']['KHOP'], kq['dem']['THIEU_TIEN']), (2, 1))
        it = {i['ma_giao_dich']: i for i in kq['items']}
        self.assertEqual((it['FT1']['ma_le_phi'], it['FT1']['le_phi_text']), ('MS03', '150.000 đồng'))
        self.assertEqual((it['FT2']['ket_qua'], it['FT2']['le_phi_text']), ('THIEU_TIEN', '250.000 đồng'))
        self.assertEqual(it['FT3']['ma_dang_ky'], b.ma_dang_ky)                 # 250.000 chỉ khớp đăng ký CNTT
        self.cb.post('/api/dangkythi/sao-ke/xac-nhan/', {'giao_dich': kq['giao_dich']}, format='json')
        a.refresh_from_db(); b.refresh_from_db(); c.refresh_from_db()
        self.assertEqual((a.trang_thai, a.so_tien_da_nop, b.trang_thai, c.trang_thai),
                         ('DA_DOI_SOAT', 150000, 'DA_DOI_SOAT', 'DA_DANG_KY'))

    def test_can_bo_nhap_ho_va_sua_hinh_thuc(self):
        r = self.cb.post(f'/api/dangkythi/dot/{self.nn.id}/them/', dict(SV, ma_sv=MA, sdt='', hinh_thuc='BAO_LUU',
                         phan_bao_luu='NDV', dot_bao_luu='Đợt II+III năm học 2024-2025'), format='json')
        self.assertEqual(r.status_code, 201, r.content)                     # cán bộ ghi được đợt ngoài danh sách
        self.assertEqual(r.json()['noi_dung_ck'], f'{MA}.Sinh Vien Demo Mot.MS03')
        x = DK.objects.get(pk=r.json()['id'])
        r = self.cb.patch(f'/api/dangkythi/dang-ky/{x.id}/hinh-thuc/', {'hinh_thuc': 'TOAN_PHAN'}, format='json')
        self.assertIn('250.000 đồng (MS01)', r.json()['message'])
        x.refresh_from_db()
        self.assertEqual((x.hinh_thuc, x.dot_bao_luu, x.phan_bao_luu), ('TOAN_PHAN', '', ''))
        dkt.doi_trang_thai(DK.objects.filter(pk=x.pk), 'DA_DOI_SOAT', 'nv1')
        x.refresh_from_db()
        self.assertEqual(x.so_tien_da_nop, 250000)
        r = self.cb.patch(f'/api/dangkythi/dang-ky/{x.id}/hinh-thuc/', {'hinh_thuc': 'BAO_LUU', 'phan_bao_luu': 'NOI',
                                                                         'dot_bao_luu': 'x'}, format='json')
        self.assertIn('chỉ sửa được khi chưa nộp', r.json()['detail'])
        y = self.cb.get(f'/api/dangkythi/dot/{self.nn.id}/xuat-du-thi/')
        ws = load_workbook(BytesIO(y.content)).active
        self.assertEqual((ws['J1'].value, ws['K1'].value, ws['K2'].value), ('Hình thức', 'Phần dự thi', 'Tất cả các phần'))

    def test_cau_hinh_le_phi_bao_luu(self):
        url = f'/api/dangkythi/dot/{self.th.id}/cau-hinh/'
        self.assertIn('không được cao hơn', self.cb.patch(url, {'le_phi_bao_luu': '300.000'}, format='json').json()['detail'])
        r = self.cb.patch(url, {'le_phi_bao_luu': '150.000', 'cac_dot_bao_luu': 'Đợt I 2025-2026\n\n Đợt II  2025-2026 \n'},
                          format='json').json()
        self.assertEqual((r['le_phi_bao_luu'], r['nhan_bao_luu'], r['ma_bao_luu']), (150000, True, 'MS04'))
        self.th.refresh_from_db()
        self.assertEqual(dkt.cac_dot_bao_luu(self.th), ['Đợt I 2025-2026', 'Đợt II 2025-2026'])
