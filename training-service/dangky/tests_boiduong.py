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
