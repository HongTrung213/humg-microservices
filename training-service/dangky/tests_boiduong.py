"""Kiểm thử đăng ký lớp bồi dưỡng chuẩn đầu ra: cấu hình, đăng ký, đối soát bằng file, cảnh báo, phân lớp, bảo lưu.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test dangky"""
import io
import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import load_workbook
from rest_framework.test import APIClient

from . import boiduong as bd
from .models import Campaign, CampaignStudent, DangKyBoiDuong, Registration
from .tests import bearer

TT = DangKyBoiDuong.TrangThai
BAI = '/api/dangky/bd/'


class BoiDuongTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=bearer('staff', 'nv.trung'))
        r = self.api.patch(BAI + 'cau-hinh/CDR_TH/', {'mo_dang_ky': '1', 'hoc_phi': '1.200.000', 'si_so_toi_thieu': 2,
                                                       'si_so_toi_da': 2, 'cho_truc_tiep': '1', 'cho_truc_tuyen': '1',
                                                       'huong_dan_nop_tien': 'Chuyển khoản: STK 123 – BIDV'},
                           format='json')
        self.assertEqual(r.status_code, 200, r.content)

    def dk(self, ma, hinh_thuc='OFFLINE', loai='CDR_TH'):
        r = self.api.post(BAI + f'sv/{ma}/dang-ky/', {'loai': loai, 'hinh_thuc': hinh_thuc, 'ho_ten': f'SV {ma}',
                                                      'lop': 'DCCTKH68', 'khoa': 'K68', 'sdt': '0912345678'},
                          format='json')
        return r

    def test_cau_hinh_kiem_tra_so_lieu(self):
        r = self.api.patch(BAI + 'cau-hinh/CDR_TH/', {'si_so_toi_thieu': 30, 'si_so_toi_da': 10}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.api.patch(BAI + 'cau-hinh/CDR_NN/', {'cho_truc_tiep': '0', 'cho_truc_tuyen': '0'}, format='json')
        self.assertEqual(r.status_code, 400)
        d = self.api.get(BAI + 'cau-hinh/').json()
        th = next(x for x in d if x['loai'] == 'CDR_TH')
        self.assertEqual((th['hoc_phi'], th['hoc_phi_text']), (1200000, '1.200.000 đồng'))
        self.assertFalse(next(x for x in d if x['loai'] == 'CDR_NN')['mo_dang_ky'])

    def test_sinh_vien_dang_ky_va_huy(self):
        self.assertEqual(self.dk('2391050001', loai='CDR_NN').status_code, 400)       # NN chưa mở
        r = self.dk('2391050001')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()['ma_dang_ky'].startswith('TH'))
        self.assertEqual(self.dk('2391050001').status_code, 400)                      # trùng
        r = self.api.post(BAI + 'sv/2391050002/dang-ky/', {'loai': 'CDR_TH', 'hinh_thuc': 'OFFLINE',
                                                           'ho_ten': 'SV', 'sdt': '123'}, format='json')
        self.assertEqual(r.status_code, 400)                                           # SĐT sai
        dk_id = DangKyBoiDuong.objects.get(ma_sv='2391050001').id
        bd.doi_trang_thai([dk_id], TT.DA_DOI_SOAT, 'canbo')
        self.assertEqual(self.api.post(BAI + f'sv/2391050001/huy/{dk_id}/').status_code, 400)  # đã đối soát
        bd.doi_trang_thai([dk_id], TT.DA_DANG_KY, 'canbo')
        self.assertEqual(self.api.post(BAI + f'sv/2391050001/huy/{dk_id}/').status_code, 200)
        self.assertEqual(self.dk('2391050001').status_code, 201)                      # hủy rồi đăng ký lại được

    def test_can_bo_nhap_ho_khi_da_dong_va_khong_can_sdt(self):
        self.api.patch(BAI + 'cau-hinh/CDR_NN/', {'cho_truc_tiep': '1'}, format='json')       # NN đang đóng đăng ký
        r = self.api.post(BAI + 'dang-ky/them/', {'loai': 'CDR_NN', 'ma_sv': '2591 050003', 'ho_ten': 'SV  Ba',
                                                  'hinh_thuc': 'OFFLINE'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()['ma_sv'], r.json()['ho_ten'], r.json()['sdt']), ('2591050003', 'SV Ba', ''))
        r = self.api.post(BAI + 'dang-ky/them/', {'loai': 'CDR_NN', 'ma_sv': '2591050003', 'ho_ten': 'SV Ba',
                                                  'hinh_thuc': 'OFFLINE'}, format='json')
        self.assertEqual(r.status_code, 400)                                           # trùng đăng ký còn hiệu lực
        for sai in ({'ma_sv': 'abc'}, {'sdt': '12'}, {'hinh_thuc': 'XYZ'}):
            d = {'loai': 'CDR_NN', 'ma_sv': '2591050004', 'ho_ten': 'SV Bốn', 'hinh_thuc': 'OFFLINE', **sai}
            self.assertEqual(self.api.post(BAI + 'dang-ky/them/', d, format='json').status_code, 400, sai)
        sv = APIClient()
        sv.credentials(HTTP_AUTHORIZATION=bearer('student', '2591050004'))
        self.assertEqual(sv.post(BAI + 'dang-ky/them/', {}, format='json').status_code, 403)
        dk_id = DangKyBoiDuong.objects.get(ma_sv='2591050003').id
        self.assertEqual(sv.delete(BAI + f'dang-ky/{dk_id}/').status_code, 403)
        self.assertEqual(self.api.delete(BAI + f'dang-ky/{dk_id}/').status_code, 204)
        self.assertFalse(DangKyBoiDuong.objects.filter(pk=dk_id).exists())

    def test_canh_bao_theo_hinh_thuc(self):
        self.dk('2391050001')
        self.dk('2391050002', 'ONLINE')
        th = next(x for x in self.api.get(BAI + 'canh-bao/').json() if x['loai'] == 'CDR_TH')
        self.assertFalse(th['du'])
        self.dk('2391050003')
        th = next(x for x in self.api.get(BAI + 'canh-bao/').json() if x['loai'] == 'CDR_TH')
        self.assertTrue(th['du'])
        self.assertEqual([(h['value'], h['tong'], h['du']) for h in th['hinh_thuc']],
                         [('OFFLINE', 2, True), ('ONLINE', 1, False)])
        self.assertEqual((th['tong'], th['chua_doi_soat']), (3, 3))

    def test_xuat_va_tai_len_file_doi_soat(self):
        for ma in ('2391050001', '2391050002', '2391050003'):
            self.dk(ma)
        r = self.api.get(BAI + 'dang-ky/xuat/?loai=CDR_TH')
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(io.BytesIO(r.content))
        ws = wb.worksheets[0]
        self.assertEqual(ws.cell(1, 12).value, 'Đã đối soát')
        ws.cell(2, 12).value = 'x'
        ws.cell(3, 12).value = 'X'
        ws.append([9, 'TH99999', '2399999999', 'Không có', '', '', '', '', '', '', '', 'x'])
        b = io.BytesIO()
        wb.save(b)
        f = SimpleUploadedFile('doi_soat.xlsx', b.getvalue())
        d = self.api.post(BAI + 'dang-ky/doi-soat/xem-truoc/', {'loai': 'CDR_TH', 'file': f}, format='multipart').json()
        self.assertEqual((d['dem']['se_doi_soat'], d['dem']['khong_tim_thay'], d['bo_trong']), (2, 1, 1))
        r = self.api.post(BAI + 'dang-ky/trang-thai/', {'ids': d['ids'], 'trang_thai': 'DA_DOI_SOAT'}, format='json')
        self.assertEqual(r.json()['ok'], 2)
        self.assertEqual(DangKyBoiDuong.objects.filter(trang_thai=TT.DA_DOI_SOAT).count(), 2)
        self.assertEqual(DangKyBoiDuong.objects.filter(trang_thai=TT.DA_DOI_SOAT).first().nguoi_doi_soat, 'nv.trung')

    def test_huy_can_ly_do(self):
        self.dk('2391050001')
        dk_id = DangKyBoiDuong.objects.get().id
        r = self.api.post(BAI + 'dang-ky/trang-thai/', {'ids': [dk_id], 'trang_thai': 'HUY'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.api.post(BAI + 'dang-ky/trang-thai/', {'ids': [dk_id], 'trang_thai': 'HUY',
                                                        'ly_do': 'Sinh viên rút'}, format='json')
        self.assertEqual(r.json()['ok'], 1)

    def test_vong_day_du_phan_lop_ket_thuc_va_bao_luu(self):
        for ma in ('2391050001', '2391050002', '2391050003'):
            self.dk(ma)
        self.dk('2391040012', 'ONLINE')
        self.dk('2391040013')                                      # chưa nộp tiền -> không vào đợt
        ids = list(DangKyBoiDuong.objects.exclude(ma_sv='2391040013').values_list('id', flat=True))
        bd.doi_trang_thai(ids, TT.DA_DOI_SOAT, 'canbo')
        r = self.api.post(BAI + 'phan-lop/', {'loai': 'CDR_TH', 'ten': 'Phân lớp CĐR TH 01/2027'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        did = r.json()['id']
        c = Campaign.objects.get(pk=did)
        self.assertEqual((c.loai, c.mode_based, c.students.count()), ('CDR_TH', True, 4))
        self.assertEqual([(g.group_code, g.learning_mode, g.capacity, g.active) for g in c.groups.order_by('group_code')],
                         [('01', 'OFFLINE', 2, False), ('02', 'OFFLINE', 2, False), ('03', 'ONLINE', 2, False)])
        self.assertEqual(bd.cho_xep('CDR_TH').count(), 1)          # chỉ còn người chưa nộp
        # trong đợt: không đổi trạng thái tay được
        ok, bo_qua = bd.doi_trang_thai(ids[:1], TT.DA_DANG_KY, 'canbo')
        self.assertEqual((ok, len(bo_qua)), (0, 1))
        self.assertEqual(self.api.delete(BAI + f'dang-ky/{ids[0]}/').status_code, 400)   # trong đợt: không xoá được
        # thêm lịch, bật nhóm 01 và 03 rồi mở
        dot = f'/api/dangky/dot/{did}/'
        for code in ('01', '03'):
            g = c.groups.get(group_code=code)
            st = self.api.get(dot + f'nhom/{g.id}/editor/').json()
            lesson = {'time_label': '', 'day_of_week': 2, 'start_period': 1, 'number_of_periods': 3, 'room': 'C401',
                      'start_date': '2027-01-04', 'end_date': '2027-02-22'}
            r = self.api.post(dot + f'nhom/{g.id}/editor/', {
                'action': 'edit', 'version': st['version'], 'group_code': code, 'capacity': 2, 'active': '1',
                'learning_mode': st['learning_mode'], 'subject_name': st['subject_name'], 'subject_code': '',
                'lessons': json.dumps([lesson])}, format='json')
            self.assertEqual(r.status_code, 200, r.content)
        g02 = c.groups.get(group_code='02')
        g02.delete()
        self.assertEqual(self.api.post(dot + 'mo-dong/').json()['status'], 'OPEN')
        g01 = c.groups.get(group_code='01')
        for ma in ('2391050001', '2391050002'):
            r = self.api.post(f'/api/dangky/sv/{ma}/dot/{did}/chon-nhom/', {'group_id': g01.id}, format='json')
            self.assertEqual(r.status_code, 200, r.content)
        r = self.api.post(f'/api/dangky/sv/2391050003/dot/{did}/chon-nhom/', {'group_id': g01.id}, format='json')
        self.assertEqual(r.status_code, 400)                        # nhóm đã đủ 2
        self.assertEqual(self.api.post(dot + 'ket-thuc-phan-lop/').status_code, 400)   # đang mở
        self.api.post(dot + 'mo-dong/')
        chau = c.students.get(student_code='2391040012')
        r = self.api.post(dot + f'sinh-vien/{chau.id}/doi-nhom/', {'group_id': c.groups.get(group_code='03').id},
                          format='json')
        self.assertEqual(r.status_code, 200, r.content)              # cán bộ xếp người chưa chọn
        sv = self.api.get(BAI + 'sv/2391050001/').json()
        self.assertEqual((sv['dang_ky'][0]['dot_id'], sv['dang_ky'][0]['nhom']), (did, '01'))
        r = self.api.post(dot + 'ket-thuc-phan-lop/')
        self.assertEqual((r.json()['xep'], r.json()['bao_luu']), (3, 1))
        self.assertEqual(DangKyBoiDuong.objects.filter(trang_thai=TT.DA_XEP_LOP).count(), 3)
        bl = DangKyBoiDuong.objects.get(ma_sv='2391050003')
        self.assertEqual((bl.trang_thai, bl.dot_id), (TT.BAO_LUU, None))
        self.assertFalse(CampaignStudent.objects.filter(campaign=c, student_code='2391050003').exists())
        self.assertEqual(self.api.post(dot + 'mo-dong/').status_code, 400)            # không mở lại
        r = self.dk('2391050001')                                    # đã xếp lớp: không tự đăng ký lại
        self.assertEqual(r.status_code, 400)
        self.assertIn('đã được xếp lớp', r.json()['detail'])
        r = self.api.post(BAI + 'dang-ky/them/', {'loai': 'CDR_TH', 'ma_sv': '2391050001', 'ho_ten': 'SV',
                                                  'hinh_thuc': 'OFFLINE'}, format='json')
        self.assertEqual(r.status_code, 201)                         # cán bộ nhập hộ khi cần học lại
        DangKyBoiDuong.objects.filter(pk=r.json()['id']).delete()
        # đợt sau: người bảo lưu vào thẳng, không phải đóng lại tiền
        c2, n, nhom = bd.tao_dot_phan_lop('CDR_TH', {}, 'canbo')
        hs = c2.students.get()
        self.assertEqual((n, hs.student_code, hs.deferral, hs.tuition), (1, '2391050003', 'Bảo lưu học phí', 'Đã nộp'))
        # xoá khỏi đợt -> trở lại danh sách chờ
        self.api.delete(f'/api/dangky/dot/{c2.id}/sinh-vien/{hs.id}/')
        self.assertEqual(bd.cho_xep('CDR_TH').filter(ma_sv='2391050003').count(), 1)
        self.assertEqual(Registration.objects.filter(student__campaign=c).count(), 3)

    def test_sinh_vien_khong_goi_api_can_bo(self):
        self.api.credentials(HTTP_AUTHORIZATION=bearer('student', '2391050001'))
        self.assertEqual(self.api.get(BAI + 'dang-ky/?loai=CDR_TH').status_code, 403)
        self.assertEqual(self.api.post(BAI + 'sv/2391050001/dang-ky/', {}, format='json').status_code, 403)


def _sao_ke(rows, ten='sao_ke.xlsx'):
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    b = io.BytesIO()
    wb.save(b)
    return SimpleUploadedFile(ten, b.getvalue())


class HocPhiQrTests(TestCase):
    """TATCPlus và mã QR học phí (tài khoản Trung tâm), đối soát bằng file sao kê."""

    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=bearer('staff', 'nv.trung'))
        r = self.api.patch(BAI + 'tai-khoan/', {'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567891',
                                                 'ten_tai_khoan': 'Trung tam NN-TH (demo)'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.api.patch(BAI + 'cau-hinh/TATCPLUS/', {'mo_dang_ky': '1', 'hoc_phi': '1.635.300', 'cho_truc_tiep': '1',
                                                     'cho_truc_tuyen': '1', 'cac_dot_bao_luu':
                                                     'Đợt 3 năm 2026 (Tháng 9, 10 năm 2026)\nĐợt 4 năm 2026'},
                       format='json')
        self.api.patch(BAI + 'cau-hinh/CDR_TH/', {'mo_dang_ky': '1', 'hoc_phi': '1200000', 'cho_truc_tiep': '1'},
                       format='json')

    def dk(self, ma, loai='TATCPLUS', **kw):
        body = {'loai': loai, 'hinh_thuc': 'OFFLINE', 'ho_ten': 'Nguyễn Văn A', 'lop': 'DCKTDI71A', 'khoa': '71',
                'sdt': '0907654321', **kw}
        return self.api.post(BAI + f'sv/{ma}/dang-ky/', body, format='json')

    def test_tai_khoan_va_cu_phap(self):
        self.assertEqual(self.api.patch(BAI + 'tai-khoan/', {'ngan_hang_bin': '999'}, format='json').status_code, 400)
        tk = self.api.get(BAI + 'tai-khoan/').json()
        self.assertEqual((tk['ngan_hang'], tk['so_tai_khoan'], tk['ten_tai_khoan'], tk['du']),
                         ('BIDV', '1234567891', 'TRUNG TAM NN-TH (DEMO)', True))
        ch = self.api.get(BAI + 'cau-hinh/TATCPLUS/').json()
        self.assertEqual(ch['mau_vi_du'], '2621010001 NguyenVanA 0907654321 TATCPlus K71')   # đúng ví dụ trên form
        self.assertEqual(ch['cac_dot_bao_luu'], ['Đợt 3 năm 2026 (Tháng 9, 10 năm 2026)', 'Đợt 4 năm 2026'])
        nn = self.api.get(BAI + 'cau-hinh/CDR_NN/').json()                        # form lớp ôn luyện CĐR
        self.assertEqual(nn['mau_vi_du'], '2621010001.Nguyen Van A.0907654321.cdrTA02')
        th = self.api.get(BAI + 'cau-hinh/CDR_TH/').json()
        self.assertEqual(th['mau_vi_du'], '2621010001.Nguyen Van A.0907654321.CNTTplus01')
        r = self.api.patch(BAI + 'cau-hinh/CDR_NN/', {'mau_noi_dung': '{HOTEN} BDNN'}, format='json')
        self.assertIn('{MSSV}', r.json()['detail'])
        r = self.api.patch(BAI + 'cau-hinh/CDR_NN/', {'mau_noi_dung': '{MSSV} {HOTENLIEN} BDNN {KHOA}'}, format='json')
        self.assertEqual(r.json()['mau_vi_du'], '2621010001 NguyenVanA BDNN K71')

    def test_qr_dung_hoc_phi_va_noi_dung(self):
        r = self.dk('2621010001')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()['ma_dang_ky'].startswith('TA'))
        x = self.api.get(BAI + 'sv/2621010001/').json()
        d = x['dang_ky'][0]
        nd = '2621010001 NguyenVanA 0907654321 TATCPlus K71'
        self.assertEqual((d['phai_nop'], d['phai_nop_text'], d['noi_dung_ck']), (1635300, '1.635.300 đồng', nd))
        self.assertIn('54071635300', d['qr'])
        self.assertIn(f'08{len(nd)}{nd}', d['qr'])
        self.assertIn('0010A00000072701240006970418011012345678910208QRIBFTTA', d['qr'])
        self.assertIn('TATCPLUS', [c['loai'] for c in x['cau_hinh']])

    def test_bao_luu_dot_truoc_khong_nop_tien(self):
        self.assertIn('không có trong danh sách', self.dk('2621010002', bao_luu_tu='Đợt 1 năm 2025').json()['detail'])
        self.assertEqual(self.dk('2621010002', bao_luu_tu='Đợt 4 năm 2026').status_code, 201)
        d = self.api.get(BAI + 'sv/2621010002/').json()['dang_ky'][0]
        self.assertEqual((d['phai_nop'], d['qr'], d['bao_luu_tu']), (0, '', 'Đợt 4 năm 2026'))

    def test_doi_chieu_sao_ke(self):
        self.dk('2621010001')                                                    # TATCPlus
        self.dk('2621010003')                                                    # TATCPlus
        self.dk('2621010004')                                                    # TATCPlus
        a = DangKyBoiDuong.objects.get(ma_sv='2621010004')
        self.dk('2391050009', loai='CDR_TH')                                     # bồi dưỡng Tin học, 1.200.000
        rows = [['Ngày GD', 'Số tham chiếu', 'Số tiền ghi có', 'Mô tả'],
                ['02/01/2027', 'FT1', 1635300, 'MBVCB.111.2621010001 NguyenVanA 0907654321 TATCPlus K71.CT tu 222'],
                ['02/01/2027', 'FT2', 1200000, '2391050009 Nguyen Van A'],                 # không có mã, đúng học phí
                ['02/01/2027', 'FT3', 600000, '2621010003 Nguyen Van A UDCNTT'],          # khoản khác cùng MSSV
                ['03/01/2027', 'FT4', 1000000, '2621010003 NguyenVanA TATCPlus K71'],     # có chữ TATCPlus, thiếu
                ['03/01/2027', 'FT5', 1635300, f'TA{a.pk:05d}2621010004'],                # ngân hàng bỏ dấu cách
                ['03/01/2027', 'FT6', 500000, 'Hoc phi HSK 2'],                           # không liên quan
                ['03/01/2027', 'FT6', 500000, 'Hoc phi HSK 2']]                           # trùng dòng
        d = self.api.post(BAI + 'sao-ke/xem-truoc/', {'file': _sao_ke(rows)}, format='multipart').json()
        self.assertEqual(d['dem'], {'KHOP': 3, 'THIEU_TIEN': 1, 'DA_NOP': 0, 'TRUNG': 1, 'KHONG_KHOP': 2})
        it = {i['ma_giao_dich']: i for i in d['items']}
        self.assertEqual(set(it), {'FT1', 'FT2', 'FT3', 'FT4', 'FT5'})               # FT3 hiện để cán bộ xem
        self.assertEqual((it['FT3']['ket_qua'], it['FT4']['phai_nop_text']), ('KHONG_KHOP', '1.635.300 đồng'))
        self.assertIn('Nội dung = cột D', d['cot'])
        r = self.api.post(BAI + 'sao-ke/xac-nhan/', {'giao_dich': d['giao_dich']}, format='json').json()
        self.assertEqual(r['dem']['KHOP'], 3)
        x = DangKyBoiDuong.objects.get(ma_sv='2621010001')
        self.assertEqual((x.trang_thai, x.so_tien_da_nop, x.ma_giao_dich, x.nguoi_doi_soat),
                         (TT.DA_DOI_SOAT, 1635300, 'FT1', 'nv.trung (sao kê)'))
        self.assertEqual(DangKyBoiDuong.objects.get(ma_sv='2621010003').trang_thai, TT.DA_DANG_KY)
        d2 = self.api.post(BAI + 'sao-ke/xem-truoc/', {'file': _sao_ke(rows)}, format='multipart').json()
        self.assertEqual(d2['dem']['TRUNG'], 5)        # tải lại: 4 giao dịch đã lưu + 1 dòng trùng, không ghi hai lần
        r = self.api.get(BAI + 'dang-ky/?loai=TATCPLUS&q=' + a.ma_dang_ky).json()      # tìm theo mã TAxxxxx
        self.assertEqual([(x['ma_sv'], x['trang_thai'], x['so_tien_da_nop_text']) for x in r['rows']],
                         [('2621010004', 'DA_DOI_SOAT', '1.635.300 đồng')])


class LopOnLuyenCdrTests(TestCase):
    """Lớp ôn luyện CĐR theo form: CNTTplus01 868.200 đồng, cdrTA02 1.740.200 đồng, nội dung MSSV.HoTen.SĐT.mã khóa."""

    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=bearer('staff', 'nv.trung'))
        self.api.patch(BAI + 'tai-khoan/', {'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567891'}, format='json')
        self.api.patch(BAI + 'cau-hinh/CDR_TH/', {'mo_dang_ky': '1', 'hoc_phi': '868.200', 'cho_truc_tiep': '1'},
                       format='json')
        self.api.patch(BAI + 'cau-hinh/CDR_NN/', {'mo_dang_ky': '1', 'hoc_phi': '1.740.200', 'cho_truc_tiep': '0',
                                                   'cho_truc_tuyen': '1'}, format='json')
        for ma, loai, ht in (('2621010009', 'CDR_NN', 'ONLINE'), ('2621010009', 'CDR_TH', 'OFFLINE')):
            r = self.api.post(BAI + f'sv/{ma}/dang-ky/', {'loai': loai, 'hinh_thuc': ht, 'ho_ten': 'Nguyễn Văn A',
                                                           'sdt': '0907654321'}, format='json')
            self.assertEqual(r.status_code, 201, r.content)

    def test_qr_va_doi_chieu_cung_mssv_hai_khoa(self):
        ds = {d['loai']: d for d in self.api.get(BAI + 'sv/2621010009/').json()['dang_ky']}
        self.assertEqual(ds['CDR_NN']['noi_dung_ck'], '2621010009.Nguyen Van A.0907654321.cdrTA02')   # ví dụ trên form
        self.assertIn('54071740200', ds['CDR_NN']['qr'])
        self.assertIn('5406868200', ds['CDR_TH']['qr'])
        rows = [['Ngày', 'Số tham chiếu', 'Ghi có', 'Diễn giải'],
                ['04/01/2027', 'A1', 1740200, '2621010009.Nguyen Van A.0907654321.cdrTA02'],
                ['04/01/2027', 'A2', 868200, '2621010009 NGUYEN VAN A 0907654321 CNTTPLUS01']]
        d = self.api.post(BAI + 'sao-ke/xem-truoc/', {'file': _sao_ke(rows)}, format='multipart').json()
        it = {i['ma_giao_dich']: (i['ket_qua'], i['loai_label']) for i in d['items']}
        self.assertEqual(it, {'A1': ('KHOP', 'CĐR Ngoại ngữ'), 'A2': ('KHOP', 'CĐR Tin học')})

    def test_khong_co_sdt_va_chuyen_lan_hai(self):
        r = self.api.post(BAI + 'dang-ky/them/', {'loai': 'CDR_TH', 'ma_sv': '2391050036', 'ho_ten': 'Trịnh Tuấn Kiên',
                                                  'hinh_thuc': 'OFFLINE'}, format='json')          # cán bộ nhập hộ, không SĐT
        dk = self.api.get(BAI + 'sv/2391050036/').json()['dang_ky'][0]
        self.assertEqual(dk['noi_dung_ck'], '2391050036.Trinh Tuan Kien.CNTTplus01')
        rows = [['Ngày', 'Số tham chiếu', 'Ghi có', 'Diễn giải'],
                ['04/01/2027', 'B1', 868200, '2391050036.Trinh Tuan Kien.CNTTplus01']]
        self.api.post(BAI + 'sao-ke/xac-nhan/', {'giao_dich': [{'ma_giao_dich': 'B1', 'so_tien': 868200,
                      'noi_dung': rows[1][3], 'thoi_gian': ''}]}, format='json')
        rows[1][1] = 'B2'                                                     # chuyển thêm lần nữa
        d = self.api.post(BAI + 'sao-ke/xem-truoc/', {'file': _sao_ke(rows)}, format='multipart').json()
        self.assertEqual([(i['ma_giao_dich'], i['ket_qua']) for i in d['items']], [('B2', 'DA_NOP')])
        self.assertEqual(r.status_code, 201)


class CauHoiTheoDotTests(TestCase):
    """Câu hỏi bổ sung theo đợt (vd TATCPlus: đã vào nhóm Zalo lớp chưa; lớp ôn: biết thông tin qua kênh nào)."""

    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=bearer('staff', 'nv.trung'))
        self.api.patch(BAI + 'cau-hinh/TATCPLUS/', {'mo_dang_ky': '1', 'hoc_phi': '1635300', 'cau_hoi': [
            {'nhan': 'Tham gia nhóm Zalo lớp TATC 2027', 'kieu': 'mot', 'lua_chon': ['Đã tham gia', 'Chưa tham gia'],
             'bat_buoc': True, 'goi_y': 'Link nhóm: https://zalo.me/g/demo'},
            {'nhan': 'Bạn biết thông tin qua kênh nào?', 'kieu': 'nhieu', 'lua_chon': ['Zalo', 'Facebook', 'Khoa']}]},
            format='json')

    def test_dang_ky_luu_cau_tra_loi_va_xuat(self):
        ch = self.api.get(BAI + 'cau-hinh/TATCPLUS/').json()
        self.assertEqual([c['ma'] for c in ch['cau_hoi']], ['q1', 'q2'])
        url = BAI + 'sv/2621010009/dang-ky/'
        base = {'loai': 'TATCPLUS', 'hinh_thuc': 'OFFLINE', 'ho_ten': 'Nguyễn Văn A', 'sdt': '0907654321'}
        r = self.api.post(url, base, format='json')
        self.assertIn('Tham gia nhóm Zalo', r.json()['detail'])
        r = self.api.post(url, dict(base, tra_loi={'q1': 'Đã tham gia', 'q2': ['Khoa', 'Zalo']}), format='json')
        self.assertEqual(r.status_code, 201, r.content)
        r = self.api.post(BAI + 'dang-ky/them/', {'loai': 'TATCPLUS', 'ma_sv': '2621010010', 'ho_ten': 'B',
                                                  'hinh_thuc': 'OFFLINE'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)                   # nhập hộ: không bắt buộc trả lời
        ds = self.api.get(BAI + 'dang-ky/', {'loai': 'TATCPLUS', 'trang_thai': ''}).json()['rows']
        x = next(d for d in ds if d['ma_sv'] == '2621010009')
        self.assertEqual(x['tra_loi'][1], {'nhan': 'Bạn biết thông tin qua kênh nào?', 'gia_tri': 'Zalo; Khoa'})
        ws = load_workbook(io.BytesIO(self.api.get(BAI + 'dang-ky/xuat/', {'loai': 'TATCPLUS'}).content)).active
        hdr = [c.value for c in ws[1]]
        self.assertEqual(hdr[-2:], ['Tham gia nhóm Zalo lớp TATC 2027', 'Bạn biết thông tin qua kênh nào?'])
        self.assertIn('Đã tham gia', [c.value for c in ws[2]] + [c.value for c in ws[3]])

    def test_cau_hoi_sai_bao_loi(self):
        r = self.api.patch(BAI + 'cau-hinh/TATCPLUS/', {'cau_hoi': '[{"nhan": "A", "kieu": "mot", "lua_chon": ["x"]}]'},
                           format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('ít nhất 2 lựa chọn', r.json()['detail'])


class LocBaoLuuTests(TestCase):
    """Lọc đăng ký bảo lưu từ đợt trước (không nộp học phí) trên danh sách lớp."""

    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=bearer('staff', 'nv.trung'))
        self.api.patch(BAI + 'cau-hinh/TATCPLUS/', {'mo_dang_ky': '1', 'hoc_phi': '1635300',
                                                    'cac_dot_bao_luu': 'Đợt 3 năm 2026'}, format='json')
        for ma, bl in (('2621010001', 'Đợt 3 năm 2026'), ('2621010002', ''), ('2621010003', '')):
            r = self.api.post(BAI + 'dang-ky/them/', {'loai': 'TATCPLUS', 'ma_sv': ma, 'ho_ten': 'A', 'hinh_thuc': 'OFFLINE',
                                                      'bao_luu_tu': bl}, format='json')
            self.assertEqual(r.status_code, 201, r.content)

    def test_loc_va_dem(self):
        url = BAI + 'dang-ky/'
        d = self.api.get(url, {'loai': 'TATCPLUS'}).json()
        self.assertEqual((d['dem']['BAO_LUU_TU'], d['dem']['BAO_LUU_CHO']), (1, 1))
        self.assertEqual([x['ma_sv'] for x in self.api.get(url, {'loai': 'TATCPLUS', 'bao_luu': '1'}).json()['rows']],
                         ['2621010001'])
        self.assertEqual(len(self.api.get(url, {'loai': 'TATCPLUS', 'bao_luu': '0'}).json()['rows']), 2)
