"""Kiểm thử phần port V16–V18: ngày nghỉ, giờ học, đề xuất của sinh viên, danh sách điểm danh, trang "Các lớp đang mở".
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test dangky"""
import io
import json
from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from . import de_xuat, export_diem_danh, group_editor, logic, ngay_nghi
from .excel_import import parse_students, parse_timetable
from .models import Campaign, ClassSchedule, Holiday, Registration, StudentRequest
from .services import RegistrationError, register_or_change, sync_student_roster, sync_timetable_rows, toggle_campaign
from .tests import bearer
from .tests_v15 import ds_phang, tkb_hinh_thuc


class NgayNghiTests(TestCase):
    def setUp(self):
        self.c = Campaign.objects.create(name='Đợt', mode_based=True, status='CLOSED')
        self.g = self.c.groups.create(group_code='01', capacity=30, learning_mode='OFFLINE')
        # Thứ 2 hằng tuần 04/01 -> 22/02/2027: 8 buổi
        self.s = ClassSchedule.objects.create(group=self.g, day_of_week=2, start_period=1, number_of_periods=3,
                                              time_label='07h00 – 09h30', start_date=date(2027, 1, 4),
                                              end_date=date(2027, 2, 22))

    def test_ngay_hoc_va_so_buoi_thuc_te(self):
        self.assertEqual(len(ngay_nghi.class_dates(self.s)), 8)
        Holiday.objects.create(name='Tết Nguyên đán', start_date=date(2027, 2, 4), end_date=date(2027, 2, 14))
        _, dicts = logic.campaign_groups(self.c)
        g = dicts[0]
        self.assertEqual((g['lesson_total'], g['lesson_off'], g['lesson_actual']), (8, 1, 7))   # nghỉ 08/02
        self.assertEqual(g['days_off'][0]['name'], 'Tết Nguyên đán')

    def test_lich_tuan_an_buoi_trung_ngay_nghi_lich_goc_giu_nguyen(self):
        Holiday.objects.create(name='Tết Nguyên đán', start_date=date(2027, 2, 4), end_date=date(2027, 2, 14))
        groups, _ = logic.campaign_groups(self.c)
        w = logic.build_week(groups, '2027-02-08')
        thu2 = w['calendar_days'][0]
        self.assertEqual((thu2['events'], thu2['cancelled'], thu2['holidays'][0]['name']), ([], 1, 'Tết Nguyên đán'))
        self.assertEqual(w['week_cancelled'], 1)
        self.assertFalse(w['week_has_events'])
        self.assertTrue(logic.build_week(groups, '2027-02-15')['week_has_events'])
        self.assertEqual(ClassSchedule.objects.get(pk=self.s.pk).end_date, date(2027, 2, 22))   # không sửa lịch gốc

    def test_kiem_tra_du_lieu(self):
        with self.assertRaisesRegex(ValueError, 'tên'):
            ngay_nghi.clean({'start_date': '2027-01-01'})
        with self.assertRaisesRegex(ValueError, 'Ngày cuối'):
            ngay_nghi.clean({'name': 'A', 'start_date': '2027-01-05', 'end_date': '2027-01-01'})
        with self.assertRaisesRegex(ValueError, '90'):
            ngay_nghi.clean({'name': 'A', 'start_date': '2027-01-01', 'end_date': '2028-01-01'})
        self.assertEqual(ngay_nghi.clean({'name': '  Tết   Dương lịch ', 'start_date': '01/01/2027'})[:3],
                         ('Tết Dương lịch', date(2027, 1, 1), date(2027, 1, 1)))      # 1 ngày: chỉ cần ngày đầu

    def test_api_them_sua_xoa_va_xung_dot_phien_ban(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        r = c.post('/api/dangky/ngay-nghi/', {'name': 'Tết Nguyên đán', 'start_date': '2027-02-04',
                                              'end_date': '2027-02-14'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIn('1 buổi học của 1 nhóm', r.json()['message'])
        hid, ver = r.json()['id'], r.json()['version']
        self.assertEqual(c.post('/api/dangky/ngay-nghi/', {'name': 'Tết Nguyên đán', 'start_date': '2027-02-04',
                                                           'end_date': '2027-02-14'}, format='json').status_code, 400)
        lst = c.get('/api/dangky/ngay-nghi/').json()['items']
        self.assertEqual((lst[0]['lesson_count'], lst[0]['group_count'], lst[0]['days']), (1, 1, 11))
        r = c.patch(f'/api/dangky/ngay-nghi/{hid}/', {'name': 'Tết', 'start_date': '2027-02-05',
                                                      'end_date': '2027-02-13', 'version': ver}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.patch(f'/api/dangky/ngay-nghi/{hid}/', {'name': 'Tết 2', 'start_date': '2027-02-05',
                                                                   'version': ver}, format='json').status_code, 409)
        self.assertEqual(c.delete(f"/api/dangky/ngay-nghi/{hid}/?version={r.json()['version']}").status_code, 200)
        self.assertFalse(Holiday.objects.exists())
        c.credentials(HTTP_AUTHORIZATION=bearer('lecturer'))
        self.assertEqual(c.get('/api/dangky/ngay-nghi/').status_code, 403)


class GioHocTests(TestCase):
    def test_clock_range(self):
        self.assertEqual(group_editor.clock_range('17h30 – 20h30'), (1050, 1230))
        self.assertEqual(group_editor.clock_range('7h00-9h30'), (420, 570))
        self.assertIsNone(group_editor.clock_range('Sáng thứ 7'))
        f = group_editor.ClassScheduleForm({'time_label': '20h30 – 17h30', 'day_of_week': 2, 'start_period': 1,
                                            'number_of_periods': 3, 'start_date': '2027-01-04',
                                            'end_date': '2027-02-22'})
        self.assertFalse(f.is_valid())
        self.assertIn('Giờ kết thúc phải sau giờ bắt đầu.', f.errors['time_label'])
        f = group_editor.ClassScheduleForm({'time_label': 'Sáng thứ 7', 'day_of_week': 7, 'start_period': 1,
                                            'number_of_periods': 3, 'start_date': '2027-01-04',
                                            'end_date': '2027-02-22'})
        self.assertTrue(f.is_valid())      # chữ cũ của TKB vẫn được giữ


class DeXuatTests(TestCase):
    def setUp(self):
        self.c = Campaign.objects.create(name='CĐR Tin học', status='CLOSED')
        sync_timetable_rows(self.c, parse_timetable(tkb_hinh_thuc()))
        sync_student_roster(self.c, parse_students(ds_phang()))
        self.c.refresh_from_db()
        toggle_campaign(self.c)
        self.c.refresh_from_db()
        self.g1, self.g11 = (self.c.groups.get(group_code=k) for k in ('01', '11'))
        self.an, self.binh = (self.c.students.get(student_code=k) for k in ('2391050001', '2391050002'))
        register_or_change(self.an, self.g1.id)
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=bearer('service'))

    def sv(self, ma, **data):
        return self.api.post(f'/api/dangky/sv/{ma}/dot/{self.c.id}/de-xuat/', data, format='json')

    def staff(self, rid, **data):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=bearer('staff', 'canbo1'))
        return c.post(f'/api/dangky/dot/{self.c.id}/de-xuat/{rid}/', data, format='json')

    def test_gui_rut_va_chi_mot_de_xuat_cho(self):
        self.assertEqual(self.sv('2391050001', kind='MODE', reason='ngắn').status_code, 400)
        self.assertEqual(self.sv('2391050001', kind='MODE', reason='Đi làm ban ngày, cần học online').status_code, 201)
        r = self.sv('2391050001', kind='DEFER', reason='Thêm một đề xuất nữa')
        self.assertIn('đang có một đề xuất', r.json()['detail'])
        st = self.api.get(f'/api/dangky/sv/2391050001/dot/{self.c.id}/').json()
        self.assertEqual((st['change_request']['status'], st['other_mode']), ('PENDING', 'ONLINE'))
        self.assertEqual(st['student']['group_code'], '01')               # lớp giữ nguyên khi chờ
        self.assertEqual(self.sv('2391050001', action='withdraw', request_id=st['change_request']['id']).status_code, 200)
        self.assertEqual(StudentRequest.objects.get().status, 'WITHDRAWN')

    def test_duyet_doi_hinh_thuc_tra_cho_cu(self):
        self.sv('2391050001', kind='MODE', reason='Đi làm ban ngày, cần học online')
        rid = StudentRequest.objects.get().id
        r = self.staff(rid, action='approve')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('Đã trả lại chỗ ở Nhóm 01', r.json()['message'])
        self.an.refresh_from_db()
        self.assertEqual(self.an.learning_mode, 'ONLINE')
        self.assertFalse(Registration.objects.filter(student=self.an).exists())
        self.assertEqual(StudentRequest.objects.get().decided_by, 'canbo1')
        register_or_change(self.an, self.g11.id)                          # tự chọn nhóm online
        toggle_campaign(self.c)                                           # đóng đợt trước khi nạp lại file
        # file Excel cũ (Trực tiếp) nạp lại không làm mất kết quả duyệt
        s = sync_student_roster(self.c, parse_students(ds_phang()))
        self.an.refresh_from_db()
        self.assertEqual(self.an.learning_mode, 'ONLINE')
        self.assertTrue(any('Giữ hình thức học đã duyệt' in w for w in s['warnings']))

    def test_tu_choi_can_ly_do_bao_luu_va_huy_bao_luu(self):
        self.sv('2391050001', kind='DEFER', reason='Thực tập ngoài tỉnh đến tháng 4')
        rid = StudentRequest.objects.get().id
        self.assertIn('lý do từ chối', self.staff(rid, action='reject').json()['detail'])
        self.assertEqual(self.staff(rid, action='approve').status_code, 200)
        self.assertFalse(Registration.objects.filter(student=self.an).exists())
        with self.assertRaisesRegex(RegistrationError, 'bảo lưu'):
            register_or_change(self.an, self.g1.id)
        self.assertIn('đã được duyệt bảo lưu', self.sv('2391050001', kind='DEFER', reason='Gửi lại lần nữa').json()['detail'])
        # danh sách cán bộ có bộ lọc Đang bảo lưu
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=bearer('staff'))
        d = c.get(f'/api/dangky/dot/{self.c.id}/de-xuat/?status=DEFERRED').json()
        self.assertEqual(len(d['items']), 1)
        det = c.get(f'/api/dangky/dot/{self.c.id}/').json()
        self.assertEqual(det['stats']['deferred_total'], 1)
        self.assertTrue(next(s for s in det['students'] if s['student_code'] == '2391050001')['deferred'])
        # file điểm danh: sinh viên bảo lưu xếp cuối sheet Chưa đăng ký, có lý do
        wb = load_workbook(io.BytesIO(export_diem_danh.to_bytes(export_diem_danh.campaign_workbook(self.c))))
        ws = wb['Chưa đăng ký']
        last = max(r for r in range(7, ws.max_row + 1) if ws.cell(r, 2).value)
        self.assertEqual(ws.cell(last, 2).value, '2391050001')
        self.assertIn('Bảo lưu đợt sau: Thực tập ngoài tỉnh', ws.cell(last, 8).value)
        # hủy bảo lưu -> đăng ký lại được
        self.assertEqual(self.staff(rid, action='undo').status_code, 200)
        register_or_change(self.an, self.g1.id)

    def test_chi_gui_khi_dot_mo(self):
        toggle_campaign(self.c)        # đóng
        self.assertIn('đã đóng', self.sv('2391050002', kind='DEFER', reason='Lý do đủ dài').json()['detail'])

    def test_mo_dot_cu_khong_tinh_sinh_vien_bao_luu(self):
        c = Campaign.objects.create(name='TATC', status='CLOSED')
        g = c.groups.create(group_code='01', capacity=30)
        ClassSchedule.objects.create(group=g, day_of_week=2, start_period=1, number_of_periods=3,
                                     start_date=date(2027, 1, 4), end_date=date(2027, 2, 22))
        a = c.students.create(student_code='2391050009', full_name='SV A')
        b = c.students.create(student_code='2391050010', full_name='SV B')
        Registration.objects.create(student=a, group=g)
        with self.assertRaisesRegex(RegistrationError, 'Còn 1 sinh viên'):
            toggle_campaign(c)
        StudentRequest.objects.create(student=b, kind='DEFER', reason='Bảo lưu', status='APPROVED')
        self.assertIn('mở', toggle_campaign(c).lower())


class XuatDiemDanhTests(TestCase):
    def test_tieu_de_lop_cdr_va_sap_xep_ten_tieng_viet(self):
        c = Campaign.objects.create(name='Phân lớp CĐR Tin học', loai='CDR_TH', semester='HK2', academic_year='2026-2027')
        g = c.groups.create(group_code='01', capacity=30, subject_name='Tin học CĐR')
        ClassSchedule.objects.create(group=g, day_of_week=3, start_period=11, number_of_periods=3, room='C401',
                                     time_label='17h30 – 20h30', start_date=date(2027, 3, 2), end_date=date(2027, 4, 27))
        for code, name in (('2391050001', 'Trần Văn Đức'), ('2391050002', 'Lê Thị Anh'), ('2391050003', 'Phạm Văn Dũng')):
            Registration.objects.create(student=c.students.create(student_code=code, full_name=name), group=g)
        ws = load_workbook(io.BytesIO(export_diem_danh.to_bytes(export_diem_danh.group_workbook(c, g))))['Nhóm 01']
        self.assertEqual(ws['F1'].value, 'DANH SÁCH SINH VIÊN LỚP BỒI DƯỠNG CĐR TIN HỌC NHÓM 01')
        self.assertEqual([ws.cell(r, 4).value for r in (8, 9, 10)], ['Anh', 'Dũng', 'Đức'])     # d trước đ
        self.assertIn('thứ 3 tiết 11, 12, 13 (17h30 – 20h30), C401', ws['F4'].value)
        self.assertEqual(ws['A4'].value, 'Sĩ số: 3/30 sinh viên')


class LopDangMoTests(TestCase):
    def test_tong_quan_chi_thong_tin_cong_khai(self):
        from .models import CauHinhLopBoiDuong
        CauHinhLopBoiDuong.objects.create(loai='CDR_TH', mo_dang_ky=True, hoc_phi=500000, ten_mon='Tin học CĐR')
        c = Campaign.objects.create(name='Đợt mở', mode_based=True, status='OPEN',
                                    end_at=timezone.now() + timedelta(days=3))
        g = c.groups.create(group_code='01', capacity=2, learning_mode='OFFLINE')
        ClassSchedule.objects.create(group=g, day_of_week=2, start_period=1, number_of_periods=3,
                                     start_date=date(2027, 1, 4), end_date=date(2027, 2, 22))
        st = c.students.create(student_code='2391050001', full_name='SV A', learning_mode='OFFLINE')
        Registration.objects.create(student=st, group=g)
        Campaign.objects.create(name='Đợt nháp', status='DRAFT')
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=bearer('service'))
        d = api.get('/api/dangky/sv/2391050002/lop-dang-mo/').json()
        self.assertEqual(d['boi_duong'][0]['mo_dang_ky'], True)
        self.assertEqual([x['campaign']['name'] for x in d['dots']], ['Đợt mở'])
        dot = d['dots'][0]
        self.assertFalse(dot['co_ten'])
        self.assertEqual((dot['groups'][0]['registered'], dot['groups'][0]['remaining']), (1, 1))
        self.assertNotIn('students', json.dumps(dot['groups']))
        self.assertTrue(api.get('/api/dangky/sv/2391050001/lop-dang-mo/').json()['dots'][0]['co_ten'])
