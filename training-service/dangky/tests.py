"""Kiểm thử đăng ký lớp TĐNN theo đợt (training-service).
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test dangky"""
import io
from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from .excel_import import parse_students, parse_timetable
from .logic import build_week
from .models import Campaign, CampaignStudent, ClassGroup, ClassSchedule, Registration
from .services import register_or_change, sync_timetable_rows


def bearer(role, username='canbo'):
    t = AccessToken()
    t['user_id'] = 3
    t['role'] = role
    t['username'] = username
    return f'Bearer {t}'


def xlsx(rows, name):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return SimpleUploadedFile(name, b.getvalue(),
                              content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


def file_tkb(cap1=28, cap2=28, bo_nhom_02=False):
    """Giống báo cáo TKBtiengAnhtangcuong (Stimulsoft): dòng tiêu đề phụ, header, nhóm chiếm nhiều dòng."""
    rows = [['TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT'], ['Ngày bắt đầu học kỳ: 07/09/2026'],
            ['Mã MH', 'Tên môn học', 'NH', 'Tổ TH', 'Số SV', 'Thứ', 'Tiết BĐ', 'Số tiết', 'Phòng', 'Thời gian học'],
            ['7010611', 'Tiếng Anh tăng cường 2', '01', '', cap1, 2, 1, 3, 'HNAB401', '07/09/2026 - 30/11/2026'],
            ['', '', '', '', '', 5, 1, 3, 'HNAB401', '07/09/2026 - 30/11/2026']]
    if not bo_nhom_02:
        rows.append(['7010611', 'Tiếng Anh tăng cường 2', '02', '', cap2, 3, 7, 3, 'HNAB402', '08/09/2026 - 01/12/2026'])
    return xlsx(rows, 'TKBtiengAnhtangcuong2061.xlsx')


def file_ds(nhom_sv=None):
    """Giống DanhsachTATC: 'Môn học: ... (mã)', 'Nhóm: 01', header, MSSV | Họ đệm | Tên | Ngày sinh | Phái | Mã lớp."""
    nhom_sv = nhom_sv or {'01': [('2521050331', 'Nguyễn Quốc', 'Anh', '11/12/2007', 'Nam', 'DCCTCT70A1')],
                          '02': [('2421010154', 'Nguyễn Phúc', 'Danh', '12/12/2005', 'Nam', 'DCDKDV69'),
                                 ('2421080071', 'Hoàng Minh', 'Hiếu', '03/10/2006', 'Nam', 'DCMTKT69_1')]}
    rows = [['Trường Đại Học Mỏ - Địa chất'], ['Danh sách sinh viên đăng ký học kỳ 1 - Năm học 2026-2027']]
    for nhom, ds in nhom_sv.items():
        rows += [['', 'Môn học:', '', 'Tiếng Anh tăng cường 2 (7010611)'], ['', 'Nhóm:', '', nhom],
                 ['STT', 'Mã SV', '', 'Họ và tên SV', '', '', '', '', '', 'Ngày sinh', '', 'Phái', 'Mã lớp']]
        for i, (ma, ho, ten, ns, phai, lop) in enumerate(ds, 1):
            rows.append([i, ma, '', ho, '', '', '', ten, '', ns, '', phai, lop])
    return xlsx(rows, 'DanhsachTATC20261.xlsx')


# ---------------------------------------------------------------- bộ đọc file (từ bản standalone)
class ParserTests(SimpleTestCase):
    def test_bao_cao_stimulsoft_cot_thua(self):
        rows = [[''] * 18 for _ in range(5)]
        rows[0][1], rows[0][3] = 'Môn học:', 'Tiếng Anh tăng cường 2 (7010611)'
        rows[1][1], rows[1][3] = 'Nhóm:', '01'
        for i, (ma, ho, ten, ns, lop) in enumerate([('2521050331', 'Nguyễn Quốc', 'Anh', '11/12/2007', 'DCCTCT70A1'),
                                                     ('2421080071', 'Hoàng Minh', 'Hiếu', '03/10/2006', 'DCMTKT69_1')], 3):
            rows[i][0], rows[i][1], rows[i][3], rows[i][7], rows[i][9], rows[i][11], rows[i][12] = \
                str(i - 2), ma, ho, ten, ns, 'Nam', lop
        with patch('dangky.excel_import._read_all', return_value={'Page 1': pd.DataFrame(rows)}):
            sv = parse_students('DanhsachTATC20261(1).xls')
        self.assertEqual([s['full_name'] for s in sv], ['Nguyễn Quốc Anh', 'Hoàng Minh Hiếu'])
        self.assertEqual((sv[0]['group_code'], sv[0]['subject_code']), ('01', '7010611'))
        self.assertEqual(sv[0]['date_of_birth'], date(2007, 12, 11))
        self.assertEqual(sv[1]['administrative_class'], 'DCMTKT69_1')

    def test_tkb_nhom_nhieu_dong_va_thoi_gian_hoc(self):
        tkb = parse_timetable(file_tkb())
        self.assertEqual([g['group_code'] for g in tkb], ['01', '02'])
        g1 = tkb[0]
        self.assertEqual((g1['capacity'], g1['subject_code'], len(g1['schedules'])), (28, '7010611', 2))
        self.assertEqual(g1['schedules'][1]['day_of_week'], 5)
        self.assertEqual((g1['schedules'][0]['start_date'], g1['schedules'][0]['end_date']),
                         (date(2026, 9, 7), date(2026, 11, 30)))

    def test_file_ds_that(self):
        sv = parse_students(file_ds())
        self.assertEqual([(s['student_code'], s['group_code']) for s in sv],
                         [('2521050331', '01'), ('2421010154', '02'), ('2421080071', '02')])


# ---------------------------------------------------------------- nghiệp vụ
class NghiepVuTests(TestCase):
    def setUp(self):
        self.c = Campaign.objects.create(name='TATC', status=Campaign.Status.OPEN)
        self.g1 = ClassGroup.objects.create(campaign=self.c, group_code='01', capacity=1)
        self.g2 = ClassGroup.objects.create(campaign=self.c, group_code='02', capacity=1)
        self.a = CampaignStudent.objects.create(campaign=self.c, student_code='A', full_name='SV A', date_of_birth=date(2000, 1, 1))
        self.b = CampaignStudent.objects.create(campaign=self.c, student_code='B', full_name='SV B', date_of_birth=date(2000, 1, 2))
        Registration.objects.create(student=self.a, group=self.g1)
        Registration.objects.create(student=self.b, group=self.g2)

    def test_doi_sang_nhom_da_du_ke_hoach_van_duoc(self):
        reg, kq = register_or_change(self.a, self.g2.id)
        self.assertEqual((reg.group_id, kq['action'], kq['old']), (self.g2.id, 'moved', '01'))
        self.assertEqual(Registration.objects.filter(group=self.g2).count(), 2)
        self.assertEqual(Registration.objects.filter(student=self.a).count(), 1)

    def test_khong_chon_nhom_cua_dot_khac(self):
        khac = Campaign.objects.create(name='Khác')
        gk = ClassGroup.objects.create(campaign=khac, group_code='01', capacity=5)
        from .services import RegistrationError
        with self.assertRaises(RegistrationError):
            register_or_change(self.a, gk.id)

    def test_import_lai_tkb_giu_nguyen_nguyen_vong_va_chan_bo_nhom_dang_co_sv(self):
        with self.assertRaises(ValueError):          # V15: chỉ nhập file khi đợt đã đóng
            sync_timetable_rows(self.c, parse_timetable(file_tkb(cap1=30)))
        self.c.status = Campaign.Status.CLOSED
        self.c.save()
        parsed = parse_timetable(file_tkb(cap1=30))
        sync_timetable_rows(self.c, parsed)
        self.g1.refresh_from_db()
        self.assertEqual(self.g1.capacity, 30)
        self.assertEqual(Registration.objects.get(student=self.a).group_id, self.g1.id)
        with self.assertRaises(ValueError):
            sync_timetable_rows(self.c, parse_timetable(file_tkb(bo_nhom_02=True)))

    def test_lich_tuan_chi_hien_trong_khoang_ngay_va_chia_lan(self):
        ClassSchedule.objects.create(group=self.g1, day_of_week=2, start_period=1, number_of_periods=3,
                                     start_date=date(2026, 9, 7), end_date=date(2026, 9, 14))
        ClassSchedule.objects.create(group=self.g2, day_of_week=2, start_period=2, number_of_periods=3,
                                     start_date=date(2026, 9, 7), end_date=date(2026, 9, 14))
        groups = list(self.c.groups.prefetch_related('schedules'))
        w = build_week(groups, '2026-09-08')
        thu2 = w['calendar_days'][0]['events']
        self.assertEqual([(e['group_code'], e['lane'], e['lane_count']) for e in thu2], [('01', 0, 2), ('02', 1, 2)])
        self.assertEqual(thu2[0]['row_span'], 3)
        self.assertFalse(build_week(groups, '2026-09-21')['week_has_events'])   # qua ngày kết thúc


# ---------------------------------------------------------------- API
class ApiTests(TestCase):
    def setUp(self):
        self.c = APIClient()

    def as_(self, role, username='nv.trung'):
        self.c.credentials(HTTP_AUTHORIZATION=bearer(role, username))
        return self.c

    def tao_dot(self, **extra):
        data = {'name': 'Tiếng Anh tăng cường HK1', 'semester': 'HK1', 'academic_year': '2026-2027',
                'timetable_file': file_tkb(), **extra}
        r = self.as_('staff').post('/api/dangky/dot/', data, format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()['id']

    def test_quyen_chi_can_bo_trung_tam(self):
        for role in ('teacher', 'khoa', 'student', ''):
            self.c.credentials(HTTP_AUTHORIZATION=bearer(role) if role else '')
            self.assertIn(self.c.get('/api/dangky/dot/').status_code, (401, 403), role)
        self.c.credentials()
        self.assertIn(self.c.get('/api/dangky/sv/2521050331/dot/').status_code, (401, 403))

    def test_luong_day_du(self):
        did = self.tao_dot()
        d = self.as_('staff').get(f'/api/dangky/dot/{did}/').json()
        self.assertEqual((d['campaign']['status'], d['stats']['group_total'], d['stats']['total_capacity']), ('DRAFT', 2, 56))
        # chưa có sinh viên -> không mở được
        self.assertEqual(self.as_('staff').post(f'/api/dangky/dot/{did}/mo-dong/').status_code, 400)
        r = self.as_('staff').post(f'/api/dangky/dot/{did}/import-sinh-vien/', {'file': file_ds()}, format='multipart')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['stats']['assigned'], 3)
        r = self.as_('staff').post(f'/api/dangky/dot/{did}/mo-dong/')
        self.assertEqual(r.json()['status'], 'OPEN')
        # đang mở: không sửa TKB / sĩ số / xoá đợt
        g = {x['group_code']: x for x in self.as_('staff').get(f'/api/dangky/dot/{did}/').json()['groups']}
        self.assertEqual(self.as_('staff').patch(f"/api/dangky/dot/{did}/nhom/{g['01']['id']}/", {'capacity': 40},
                                                 format='json').status_code, 400)
        self.assertEqual(self.as_('staff').delete(f'/api/dangky/dot/{did}/').status_code, 400)
        # sinh viên (Gateway gọi bằng token dịch vụ)
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        ds = self.c.get('/api/dangky/sv/2521050331/dot/').json()
        self.assertEqual([(x['id'], x['group_code'], x['is_open']) for x in ds], [(did, '01', True)])
        sv = self.c.get(f'/api/dangky/sv/2521050331/dot/{did}/').json()
        self.assertEqual(sv['student']['group_code'], '01')
        self.assertTrue(all(e['group_code'] == '01' for day in sv['week']['calendar_days'] for e in day['events']))
        r = self.c.post(f'/api/dangky/sv/2521050331/dot/{did}/chon-nhom/', {'group_id': g['02']['id']}, format='json')
        self.assertEqual(r.json()['message'], 'Đã đổi nguyện vọng từ Nhóm 01 sang Nhóm 02.')
        snap = {s['group_code']: s for s in self.c.get(f'/api/dangky/dot/{did}/si-so/').json()['groups']}
        self.assertEqual((snap['01']['registered'], snap['02']['registered']), (0, 3))
        # MSSV ngoài danh sách
        self.assertEqual(self.c.get(f'/api/dangky/sv/9999999999/dot/{did}/').status_code, 403)
        self.assertEqual(self.c.post(f'/api/dangky/sv/9999999999/dot/{did}/chon-nhom/', {'group_id': g['01']['id']},
                                     format='json').status_code, 403)
        # đóng -> không đổi nữa; xuất Excel đúng mẫu
        self.as_('staff').post(f'/api/dangky/dot/{did}/mo-dong/')
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        self.assertEqual(self.c.post(f'/api/dangky/sv/2521050331/dot/{did}/chon-nhom/', {'group_id': g['01']['id']},
                                     format='json').status_code, 400)
        r = self.as_('staff').get(f"/api/dangky/dot/{did}/nhom/{g['02']['id']}/xuat/?mau=cu")
        ws = load_workbook(io.BytesIO(r.content)).active
        self.assertEqual(ws['H5'].value, 'Nhóm: 02')
        self.assertEqual(ws.cell(8, 3).value, 'Họ và tên SV')
        ten = {(ws.cell(i, 3).value, ws.cell(i, 4).value) for i in (9, 10, 11)}
        self.assertIn(('Nguyễn Quốc', 'Anh'), ten)
        r = self.as_('staff').get(f'/api/dangky/dot/{did}/xuat/?mau=cu')
        self.assertEqual(load_workbook(io.BytesIO(r.content)).sheetnames, ['Nhóm 01', 'Nhóm 02'])
        # V17: mặc định là mẫu điểm danh – Tổng hợp, Chưa đăng ký, mỗi nhóm một sheet 15 buổi
        r = self.as_('staff').get(f'/api/dangky/dot/{did}/xuat/')
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames[:2], ['Tổng hợp', 'Chưa đăng ký'])
        ws = wb['Nhóm 02']
        self.assertEqual(ws['F1'].value, 'DANH SÁCH SINH VIÊN LỚP TATC NHÓM 02')
        self.assertEqual([ws.cell(6, c).value for c in (1, 2, 3, 5, 6, 20, 21, 22)],
                         ['STT', 'Mã SV', 'Họ và tên SV', 'SĐT', 1, 15, 'Tổng số', 'GHI CHÚ'])

    def test_sua_lich_si_so_sinh_vien_va_xoa_dot(self):
        did = self.tao_dot()
        self.as_('staff').post(f'/api/dangky/dot/{did}/import-sinh-vien/', {'file': file_ds()}, format='multipart')
        d = self.as_('staff').get(f'/api/dangky/dot/{did}/').json()
        g1 = d['groups'][0]
        self.assertEqual(self.as_('staff').patch(f"/api/dangky/dot/{did}/nhom/{g1['id']}/", {'capacity': 0},
                                                 format='json').status_code, 400)
        self.as_('staff').patch(f"/api/dangky/dot/{did}/nhom/{g1['id']}/", {'capacity': 25}, format='json')
        r = self.as_('staff').post(f"/api/dangky/dot/{did}/nhom/{g1['id']}/lich/", {
            'day_of_week': 7, 'start_period': 12, 'number_of_periods': 3, 'start_date': '2026-09-12',
            'end_date': '2026-11-28'}, format='json')
        self.assertEqual(r.status_code, 400)                         # tiết 12 + 3 > 13
        r = self.as_('staff').post(f"/api/dangky/dot/{did}/nhom/{g1['id']}/lich/", {
            'day_of_week': 7, 'start_period': 7, 'number_of_periods': 3, 'room': 'C401', 'start_date': '12/09/2026',
            'end_date': '28/11/2026'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        sid = ClassSchedule.objects.get(room='C401').id
        self.as_('staff').patch(f"/api/dangky/dot/{did}/nhom/{g1['id']}/lich/{sid}/", {
            'day_of_week': 7, 'start_period': 1, 'number_of_periods': 2, 'room': 'C402', 'start_date': '2026-09-12',
            'end_date': '2026-11-28'}, format='json')
        self.assertEqual(ClassSchedule.objects.get(pk=sid).room, 'C402')
        st = d['students'][0]
        r = self.as_('staff').patch(f"/api/dangky/dot/{did}/sinh-vien/{st['id']}/",
                                    {'full_name': 'Tên Mới', 'date_of_birth': '2007-12-11'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(CampaignStudent.objects.get(pk=st['id']).full_name, 'Tên Mới')
        # đổi nhóm hộ: chỉ khi đang mở
        self.assertEqual(self.as_('staff').post(f"/api/dangky/dot/{did}/sinh-vien/{st['id']}/doi-nhom/",
                                                {'group_id': d['groups'][1]['id']}, format='json').status_code, 400)
        self.as_('staff').delete(f"/api/dangky/dot/{did}/sinh-vien/{st['id']}/")
        self.assertFalse(CampaignStudent.objects.filter(pk=st['id']).exists())
        r = self.as_('staff').delete(f'/api/dangky/dot/{did}/')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Campaign.objects.filter(pk=did).exists())

    def test_hen_gio_mo_va_file_sai(self):
        mai = (timezone.localtime() + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        did = self.tao_dot(start_at=mai)
        self.as_('staff').post(f'/api/dangky/dot/{did}/import-sinh-vien/', {'file': file_ds()}, format='multipart')
        self.assertEqual(self.as_('staff').post(f'/api/dangky/dot/{did}/mo-dong/').json()['status'], 'SCHEDULED')
        self.c.credentials(HTTP_AUTHORIZATION=bearer('service'))
        self.assertFalse(self.c.get('/api/dangky/sv/2521050331/dot/').json()[0]['is_open'])
        r = self.as_('staff').post('/api/dangky/dot/', {'name': 'X', 'timetable_file': SimpleUploadedFile('a.csv', b'x')},
                                   format='multipart')
        self.assertEqual(r.status_code, 400)
        r = self.as_('staff').post('/api/dangky/dot/', {'name': 'X', 'timetable_file': file_ds()}, format='multipart')
        self.assertEqual(r.status_code, 400)                         # nhầm file DS vào ô TKB
        self.assertEqual(Campaign.objects.filter(name='X').count(), 0)
