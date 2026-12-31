"""Câu hỏi bổ sung theo đợt trên Gateway: mẫu từ form cũ, trình sửa (modal) ở 3 trang cán bộ, câu hỏi trên form sinh
viên và gom câu trả lời gửi về service. Dữ liệu service được giả lập."""
import json
from unittest import mock

from django.http import QueryDict
from django.test import SimpleTestCase, TestCase

from gateway import cau_hoi_mau as cq
from users import tests_boiduong as tb, tests_chungnhan as tc, tests_dangkythi as td
from users.tests_dangky import PW, resp, tao

HOAN = [{'ma': 'q1', 'nhan': 'Bạn đã đăng ký thi đợt trước nhưng xin hoãn thi hoặc vắng thi?', 'kieu': 'mot',
         'lua_chon': ['Đã xin hoãn thi', 'Vắng thi (bỏ thi)'], 'bat_buoc': False, 'goi_y': 'Gọi https://cfi.example.vn',
         'hien_khi': None},
        {'ma': 'q2', 'nhan': 'Lý do vắng thi', 'kieu': 'doan', 'lua_chon': [], 'bat_buoc': True, 'goi_y': '',
         'hien_khi': {'ma': 'q1', 'gia_tri': 'Vắng thi (bỏ thi)'}},
        {'ma': 'q3', 'nhan': 'Kênh biết thông tin', 'kieu': 'nhieu', 'lua_chon': ['Zalo', 'Facebook'], 'bat_buoc': True,
         'goi_y': '', 'hien_khi': None}]


class MauTests(SimpleTestCase):
    def test_mau_theo_form_cu_va_dieu_kien(self):
        m = cq.mau('chung_nhan')
        self.assertEqual([c['ma'] for c in m], ['q1', 'q2'])
        self.assertEqual(m[1]['hien_khi'], {'ma': 'q1', 'gia_tri': 'Nhờ người nhận hộ (mang giấy ủy quyền)'})
        self.assertIn('Đợt II năm học 2026-2027', cq.mau('thi_cdr', 'Đợt II năm học 2026-2027')[0]['nhan'])
        self.assertNotIn('CCCD', json.dumps(cq.mau('tatcplus'), ensure_ascii=False))
        self.assertFalse(any(x['cau'].get('hien_khi') for x in cq.thu_vien()))

    def test_gom_tra_loi(self):
        q = QueryDict(mutable=True)
        q.setlist('cq_q1', ['A'])
        q.setlist('cq_q3', ['Zalo', 'Facebook'])
        q.setlist('cq_q4', [''])
        q.setlist('sdt', ['0900000000'])
        self.assertEqual(cq.tra_loi_tu_form(q), {'q1': 'A', 'q3': ['Zalo', 'Facebook']})
        self.assertIsNone(cq.json_tu_form({'cau_hoi': '{x'}))
        self.assertEqual(cq.json_tu_form({'cau_hoi': '[{"nhan": "A"}]'}), [{'nhan': 'A'}])


class CanBoTests(TestCase):
    def setUp(self):
        tao('nv1', 'staff')
        self.client.login(username='nv1', password=PW)

    def test_thi_cdr_modal_va_luu(self):
        goc = td.DangKyThiCanBoTests.fake(None)

        def fake(request, method, url, data=None, files=None, params=None):
            r = goc(request, method, url, data, files, params)
            if url.endswith('dangkythi/dot/'):                         # đợt trước đã có câu hỏi -> chép được
                r.json()['dot'][0]['cau_hoi'] = HOAN[:1]
            return r
        with mock.patch('gateway.dangkythi_views.call_api', side_effect=fake):
            r = self.client.get('/admin/dang-ky-thi/?dot=9')
        self.assertContains(r, 'Câu hỏi của đợt')
        self.assertContains(r, 'id="cauHoiModal-cq-mau"')
        self.assertContains(r, 'Dùng mẫu form cũ')
        self.assertContains(r, 'Chép từ đợt khác')
        with mock.patch('gateway.dangkythi_views.call_api', return_value=resp(200, {'message': 'Đã lưu'})) as api:
            self.client.post('/admin/dang-ky-thi/9/cau-hoi/', {'cau_hoi': json.dumps(HOAN)})
        self.assertTrue(api.call_args.args[2].endswith('dangkythi/dot/9/cau-hinh/'))
        self.assertEqual(api.call_args.kwargs['data'], {'cau_hoi': HOAN})
        with mock.patch('gateway.dangkythi_views.call_api') as api:
            self.client.post('/admin/dang-ky-thi/9/cau-hoi/', {'cau_hoi': '{hỏng'})
        api.assert_not_called()

    def test_boi_duong_va_chung_nhan(self):
        with mock.patch('gateway.boiduong_views.call_api', return_value=resp(200, {'message': 'Đã lưu'})) as api:
            self.client.post('/admin/lop-boi-duong-cdr/cau-hoi/TATCPLUS/', {'cau_hoi': json.dumps(HOAN[:1])})
        self.assertTrue(api.call_args.args[2].endswith('bd/cau-hinh/TATCPLUS/'))
        self.assertEqual(api.call_args.kwargs['data']['cau_hoi'][0]['ma'], 'q1')
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, {'message': 'Đã lưu'})) as api:
            self.client.post('/admin/dang-ky-chung-nhan/cau-hoi/', {'cau_hoi': '[]'})
        self.assertTrue(api.call_args.args[2].endswith('chungnhan/cau-hinh/'))
        self.assertEqual(api.call_args.kwargs['data'], {'cau_hoi': []})
        tl = [{'nhan': 'Bạn nhận chứng nhận thế nào?', 'gia_tri': 'Tự nhận tại Trung tâm'}]
        ds = {'cau_hinh': dict(tc.CH, cau_hoi=[]), 'rows': [dict(tc.DK, tra_loi=tl)], 'dem': {'CHO_XU_LY': 1},
              'cac_ky': [], 'tong': 1}
        with mock.patch('gateway.chungnhan_views.call_api', return_value=resp(200, ds)):
            r = self.client.get('/admin/dang-ky-chung-nhan/')
        self.assertContains(r, 'Câu trả lời trên form (1)')
        self.assertContains(r, 'Tự nhận tại Trung tâm')
        self.assertContains(r, 'Đợt đã có 1 đăng ký')


SV = [{'id': 5, 'ma_sv': '2591050001', 'ho_ten': 'Sinh Viên Demo Một', 'ngay_sinh': '2005-03-02', 'lop': 'DCCTKT70',
       'khoa_hoc': 'K70', 'so_dien_thoai': '0900000000', 'email_truong': ''}]


def chua_dat(url, ttl=60, timeout=8):
    return {'check_dat_tin_hoc': False, 'check_dat_ngoai_ngu': False} if 'cdr-status' in url else SV


class SinhVienTests(TestCase):
    def setUp(self):
        tao('2591050001', 'student')
        self.client.login(username='2591050001', password=PW)

    def test_form_thi_co_cau_hoi_dieu_kien_va_gui_tra_loi(self):
        dot = dict(td.DOT, cau_hoi=HOAN)
        tq = resp(200, {'dot_mo': [dot], 'dang_ky': [], 'tai_khoan': td.TK})
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=chua_dat), \
                mock.patch('gateway.dangkythi_views.requests.get', return_value=tq):
            r = self.client.get('/dang-ky-thi-cdr/')
            self.assertContains(r, 'name="cq_q1" value="Vắng thi (bỏ thi)"')
            self.assertContains(r, 'data-cq-hien-ma="q1" data-cq-hien-gt="Vắng thi (bỏ thi)" hidden')
            self.assertContains(r, 'data-cq-nhieu-bat-buoc')
            self.assertContains(r, '<a href="https://cfi.example.vn"', html=False)
            with mock.patch('gateway.dangkythi_views.requests.post', return_value=resp(201, {'message': 'OK'})) as p:
                self.client.post('/dang-ky-thi-cdr/', {'dot_id': '9', 'sdt': '0900000000', 'cq_q1': 'Vắng thi (bỏ thi)',
                                                       'cq_q2': 'Ốm', 'cq_q3': ['Zalo', 'Facebook']})
        self.assertEqual(p.call_args.kwargs['json']['tra_loi'],
                         {'q1': 'Vắng thi (bỏ thi)', 'q2': 'Ốm', 'q3': ['Zalo', 'Facebook']})

    def test_lop_boi_duong_va_chung_nhan(self):
        ch = dict(tb.CH_TATC, cau_hoi=[dict(HOAN[2], ma='q1')])
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=chua_dat), \
                mock.patch('gateway.dangky_views.requests.get', return_value=resp(
                    200, {'cau_hinh': [tb.CH, ch], 'dang_ky': [dict(tb.DK, tra_loi=[{'nhan': 'Kênh', 'gia_tri': 'Zalo'}])],
                          'tai_khoan': tb.TK})):
            r = self.client.get('/dang-ky-lop-boi-duong/')
        self.assertContains(r, 'id="cq-TATCPLUS-q1-1"')
        self.assertContains(r, 'Câu trả lời trên form (1)')
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=chua_dat), \
                mock.patch('gateway.dangky_views.requests.post', return_value=resp(201, {'message': 'OK'})) as p:
            self.client.post('/dang-ky-lop-boi-duong/', {'loai': 'TATCPLUS', 'hinh_thuc': 'OFFLINE', 'sdt': '0900000000',
                                                        'cq_q1': 'Zalo'})
        self.assertEqual(p.call_args.kwargs['json']['tra_loi'], {'q1': 'Zalo'})
        cn_ch = dict(tc.CH, cau_hoi=cq.mau('chung_nhan'))
        for c in cn_ch['cau_hoi']:
            c.setdefault('hien_khi', None)
            c.setdefault('lua_chon', [])
        with mock.patch('gateway.boiduong_views._cached_get_json', side_effect=lambda url, ttl=60, timeout=8:
                        tc.cdr() if 'cdr-status' in url else tc.SV), \
                mock.patch('gateway.chungnhan_views.requests.get', return_value=resp(200, {'cau_hinh': cn_ch, 'dang_ky': []})):
            r = self.client.get('/dang-ky-chung-nhan/')
        self.assertContains(r, 'name="cq_q2"')
        self.assertContains(r, 'data-cq-hien-ma="q1"')
