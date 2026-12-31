"""Câu hỏi bổ sung theo đợt: kiểm tra định nghĩa, câu trả lời, câu hỏi điều kiện, xuất Excel; tích hợp đăng ký thi."""
from io import BytesIO

from django.test import SimpleTestCase, TestCase
from openpyxl import load_workbook

from . import cau_hoi as ch
from .models import DangKyThi as DK
from .tests_dangkythi import MA, SV, api, tao_dot

HOAN = {'nhan': 'Bạn đã đăng ký đợt trước nhưng xin hoãn thi hoặc vắng thi?', 'kieu': 'mot', 'bat_buoc': True,
        'lua_chon': ['Không', 'Đã xin hoãn thi đợt trước', 'Vắng thi đợt trước']}
LY_DO = {'nhan': 'Lý do vắng thi', 'kieu': 'doan', 'bat_buoc': True,
         'hien_khi': {'ma': 'q1', 'gia_tri': 'Vắng thi đợt trước'}}


class ChuanHoaTests(SimpleTestCase):
    def test_gan_ma_lam_sach_va_dieu_kien(self):
        ds = ch.chuan_hoa([dict(HOAN, ma='q1', lua_chon='Không\n Đã xin hoãn thi đợt trước \nVắng thi đợt trước\nKhông'),
                           dict(LY_DO, ma='moi')])
        self.assertEqual([c['ma'] for c in ds], ['q1', 'q2'])
        self.assertEqual(ds[0]['lua_chon'], HOAN['lua_chon'])               # bỏ trùng, bỏ khoảng trắng
        self.assertEqual(ds[1]['hien_khi'], {'ma': 'q1', 'gia_tri': 'Vắng thi đợt trước'})
        self.assertEqual(ch.chuan_hoa(None), [])

    def test_loi_de_hieu(self):
        for ds, loi in (([{'nhan': '', 'kieu': 'ngan'}], 'chưa có nội dung'),
                        ([{'nhan': 'A', 'kieu': 'mot', 'lua_chon': ['x']}], 'ít nhất 2 lựa chọn'),
                        ([{'nhan': 'A', 'kieu': 'xyz'}], 'kiểu trả lời'),
                        ([LY_DO], 'Chọn một'),
                        ([dict(HOAN, ma='q1'), dict(LY_DO, hien_khi={'ma': 'q1', 'gia_tri': 'Khác'})], 'không có trong'),
                        ([{'nhan': f'C{i}'} for i in range(16)], 'Tối đa 15')):
            with self.assertRaisesRegex(ch.CauHoiError, loi):
                ch.chuan_hoa(ds)


class TraLoiTests(SimpleTestCase):
    def setUp(self):
        self.ds = ch.chuan_hoa([dict(HOAN, ma='q1'), dict(LY_DO, ma='q2'),
                                {'nhan': 'Kênh biết thông tin', 'kieu': 'nhieu', 'lua_chon': ['Zalo', 'Facebook', 'Khoa']},
                                {'nhan': 'Email thường dùng', 'kieu': 'email'}, {'nhan': 'Ngày thi trước', 'kieu': 'ngay'}])

    def test_cau_phu_chi_bat_buoc_khi_hien(self):
        tl = ch.kiem_tra(self.ds, {'q1': 'Không', 'q2': 'bỏ qua vì không áp dụng', 'q3': ['Khoa', 'Zalo', 'Lạ']})
        self.assertEqual([(t['ma'], t['gia_tri']) for t in tl], [('q1', 'Không'), ('q3', ['Zalo', 'Khoa'])])
        with self.assertRaisesRegex(ch.CauHoiError, 'Lý do vắng thi'):
            ch.kiem_tra(self.ds, {'q1': 'Vắng thi đợt trước'})
        tl = ch.kiem_tra(self.ds, {'q1': 'Vắng thi đợt trước', 'q2': 'Ốm', 'q5': '2026-10-04'})
        self.assertEqual(ch.chu(tl[1]), 'Ốm')
        self.assertEqual(tl[2]['gia_tri'], '2026-10-04')

    def test_bat_buoc_kieu_va_can_bo_nhap_ho(self):
        with self.assertRaisesRegex(ch.CauHoiError, 'Vui lòng trả lời'):
            ch.kiem_tra(self.ds, {})
        self.assertEqual(ch.kiem_tra(self.ds, {}, bat_buoc=False), [])
        for du, loi in (({'q1': 'Có'}, 'Lựa chọn không hợp lệ'), ({'q1': 'Không', 'q4': 'abc'}, 'Email'),
                        ({'q1': 'Không', 'q5': '31/02/2026'}, 'Ngày')):
            with self.assertRaisesRegex(ch.CauHoiError, loi):
                ch.kiem_tra(self.ds, du)

    def test_cot_xuat_giu_cau_da_xoa(self):
        cu = [{'ma': 'q9', 'nhan': 'Câu cũ đã xoá', 'gia_tri': 'A'}]
        tieu_de, lay = ch.cot_xuat(self.ds[:1], [cu, [{'ma': 'q1', 'nhan': 'x', 'gia_tri': 'Không'}]])
        self.assertEqual(tieu_de, [HOAN['nhan'], 'Câu cũ đã xoá'])
        self.assertEqual(lay(cu), ['', 'A'])


class DangKyThiCauHoiTests(TestCase):
    def setUp(self):
        self.cb, self.gw = api('staff'), api('service')
        self.dot = tao_dot()

    def test_cau_hinh_dang_ky_va_xuat(self):
        url = f'/api/dangkythi/dot/{self.dot.id}/cau-hinh/'
        self.assertEqual(self.cb.patch(url, {'cau_hoi': '[{"nhan": "A", "kieu": "mot"}]'}, format='json').status_code, 400)
        r = self.cb.patch(url, {'cau_hoi': [HOAN, dict(LY_DO, ma='x')]}, format='json')
        self.assertEqual([c['ma'] for c in r.json()['cau_hoi']], ['q1', 'q2'])
        dk = f'/api/dangkythi/sv/{MA}/dang-ky/{self.dot.id}/'
        r = self.gw.post(dk, SV, format='json')
        self.assertIn('Vui lòng trả lời', r.json()['detail'])
        r = self.gw.post(dk, dict(SV, tra_loi={'q1': 'Vắng thi đợt trước', 'q2': 'Trùng lịch thi học kỳ'}), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(DK.objects.get(ma_sv=MA).tra_loi[1]['gia_tri'], 'Trùng lịch thi học kỳ')
        r = self.cb.post(f'/api/dangkythi/dot/{self.dot.id}/them/', dict(SV, ma_sv='2591050002'), format='json')
        self.assertEqual(r.status_code, 201, r.content)                   # cán bộ nhập hộ: được để trống
        ds = self.cb.get(f'/api/dangkythi/dot/{self.dot.id}/').json()
        x = next(d for d in ds['rows'] if d['ma_sv'] == MA)
        self.assertEqual(x['tra_loi'][0], {'nhan': HOAN['nhan'], 'gia_tri': 'Vắng thi đợt trước'})
        ws = load_workbook(BytesIO(self.cb.get(f'/api/dangkythi/dot/{self.dot.id}/xuat-doi-soat/').content)).active
        hdr = [c.value for c in ws[1]]
        self.assertEqual(hdr[-2:], [HOAN['nhan'], 'Lý do vắng thi'])
        self.assertEqual(hdr[15], 'Đã đối soát')                           # cột cũ giữ nguyên vị trí
