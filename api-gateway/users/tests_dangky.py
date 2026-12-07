"""Kiểm thử giao diện đăng ký lớp TĐNN trên Gateway (dữ liệu ở training-service được giả lập).
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test users"""
from unittest import mock

from django.test import TestCase

from users.tests import make_user

PW = 'Trung#Tam2026'


def tao(username, role):
    u = make_user(username, role)
    u.set_password(PW)
    u.save()
    return u


def resp(status=200, data=None, content=b'', headers=None):
    r = mock.Mock(status_code=status, content=content, headers=headers or {})
    r.json = lambda: data
    return r


DOT = {'id': 5, 'name': 'Tiếng Anh tăng cường 2', 'semester': 'HK1', 'academic_year': '2026-2027', 'status': 'OPEN',
       'status_label': 'Đang mở', 'start_at': None, 'end_at': '2026-12-20T17:00:00+07:00',
       'created_at': '2026-12-01T08:00:00+07:00', 'updated_at': '2026-12-01T08:00:00+07:00'}
NHOM = [{'id': 11, 'group_code': '01', 'subject_name': 'Tiếng Anh tăng cường 2', 'subject_code': '7010611', 'capacity': 28,
         'registered': 28, 'remaining': 0, 'over_plan_count': 0, 'is_over_plan': False, 'is_at_plan': True, 'percent': 100,
         'schedules': [{'id': 1, 'day_of_week': 2, 'start_period': 1, 'end_period': 3, 'number_of_periods': 3, 'room': 'HNAB401',
                        'start_date': '2026-09-07', 'end_date': '2026-11-30'}],
         'study_start': '2026-09-07', 'study_end': '2026-11-30', 'session_count': 1, 'study_status': 'active',
         'study_status_label': 'Đang học', 'students': []},
        {'id': 12, 'group_code': '02', 'subject_name': '', 'subject_code': '', 'capacity': 28, 'registered': 30, 'remaining': 0,
         'over_plan_count': 2, 'is_over_plan': True, 'is_at_plan': False, 'percent': 100, 'schedules': [],
         'study_start': None, 'study_end': None, 'session_count': 0, 'study_status': 'unknown',
         'study_status_label': 'Chưa có lịch', 'students': []}]
TUAN = {'week_start': '2026-09-07', 'week_end': '2026-09-13', 'prev_week': '2026-08-31', 'next_week': '2026-09-14',
        'period_labels': list(range(1, 13)), 'week_has_events': True,
        'calendar_days': [{'day_of_week': 2, 'label': 'Thứ 2', 'date': '2026-09-07', 'events': [
            {'group_id': 11, 'group_code': '01', 'room': 'HNAB401', 'start_period': 1, 'end_period': 3, 'lane': 0, 'lane_count': 1,
             'row_offset': 0, 'row_span': 3, 'start_date': '2026-09-07', 'end_date': '2026-11-30', 'registered': 28, 'capacity': 28}]}]
        + [{'day_of_week': d, 'label': f'Thứ {d}', 'date': f'2026-09-{6 + d - 1:02d}', 'events': []} for d in range(3, 8)]}


class PhanQuyenTests(TestCase):
    def test_trang_quan_tri_chi_can_bo_trung_tam(self):
        for role in ('teacher', 'khoa', 'student'):
            tao(f'u_{role}', role)
            self.client.login(username=f'u_{role}', password=PW)
            self.assertEqual(self.client.get('/admin/dang-ky-lop/').status_code, 403, role)
            self.assertEqual(self.client.get('/admin/dang-ky-lop/5/').status_code, 403, role)
            self.client.logout()

    def test_trang_sinh_vien_bat_buoc_dang_nhap(self):
        r = self.client.get('/dang-ky-lop-tdnn/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/dang-nhap/', r['Location'])

    def test_can_bo_vao_trang_sv_duoc_chuyen_ve_quan_tri(self):
        tao('nv', 'staff')
        self.client.login(username='nv', password=PW)
        r = self.client.get('/dang-ky-lop-tdnn/')
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/')


class QuanTriTests(TestCase):
    def setUp(self):
        tao('nv1', 'staff')
        self.client.login(username='nv1', password=PW)

    def test_chi_tiet_dot_hien_nhom_lich_tuan_va_sinh_vien(self):
        d = {'campaign': DOT, 'editable': False, 'is_open': True, 'groups': NHOM, 'week': TUAN,
             'stats': {'student_total': 58, 'registered_total': 58, 'unregistered_total': 0, 'total_capacity': 56,
                       'capacity_warning': 2, 'group_total': 2, 'percent': 100},
             'students': [{'id': 1, 'student_code': '2521050331', 'full_name': 'Nguyễn Quốc Anh', 'date_of_birth': '2007-12-11',
                           'gender': 'Nam', 'administrative_class': 'DCCTCT70A1', 'hl': '', 'note': '', 'group_id': 11, 'group_code': '01'}]}
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(200, d)):
            r = self.client.get('/admin/dang-ky-lop/5/')
        self.assertContains(r, 'Vượt kế hoạch +2')
        self.assertContains(r, 'Nguyễn Quốc Anh')
        self.assertContains(r, 'data-bs-target="#nhomModal11"')          # khối lịch tuần mở danh sách nhóm
        self.assertContains(r, 'nhiều hơn tổng sĩ số kế hoạch')

    def test_tao_dot_gui_file_tkb_va_sang_buoc_2(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(201, {'id': 9, 'message': 'Bước 1 hoàn tất'})) as api:
            r = self.client.post('/admin/dang-ky-lop/', {'name': 'Đợt 1', 'semester': 'HK1', 'academic_year': '2026-2027',
                                                         'timetable_file': SimpleUploadedFile('tkb.xlsx', b'PK\x03\x04x')})
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/9/buoc-2/')
        kw = api.call_args.kwargs
        self.assertIn('timetable_file', kw['files'])
        self.assertEqual(kw['data']['name'], 'Đợt 1')

    def test_loi_nghiep_vu_hien_nguyen_van(self):
        with mock.patch('gateway.dangky_views.call_api', return_value=resp(400, {'detail': 'Còn 3 sinh viên chưa được xếp vào Nhóm.'})):
            r = self.client.post('/admin/dang-ky-lop/5/mo-dong/', follow=False)
        self.assertEqual(r['Location'], '/admin/dang-ky-lop/5/')
        msgs = [str(m) for m in r.wsgi_request._messages]
        self.assertIn('Còn 3 sinh viên chưa được xếp vào Nhóm.', msgs)


class SinhVienTests(TestCase):
    def setUp(self):
        tao('2521050331', 'student')
        self.client.login(username='2521050331', password=PW)

    def test_mssv_lay_tu_tai_khoan_va_chon_nhom(self):
        sv = {'campaign': DOT, 'is_open': True, 'groups': NHOM, 'week': TUAN,
              'student': {'id': 1, 'student_code': '2521050331', 'full_name': 'Nguyễn Quốc Anh', 'date_of_birth': '2007-12-11',
                          'administrative_class': 'DCCTCT70A1', 'group_id': 11, 'group_code': '01'}}
        with mock.patch('gateway.dangky_views.requests.get', return_value=resp(200, sv)) as g:
            r = self.client.get('/dang-ky-lop-tdnn/5/')
        self.assertIn('/dangky/sv/2521050331/dot/5/', g.call_args.args[0])
        self.assertContains(r, 'NHÓM CỦA BẠN')
        self.assertContains(r, 'Chọn nhóm này')                            # nhóm 02 (không phải nhóm của mình)
        with mock.patch('gateway.dangky_views.requests.post',
                        return_value=resp(200, {'message': 'Đã đổi nguyện vọng từ Nhóm 01 sang Nhóm 02.', 'action': 'moved'})) as p:
            r = self.client.post('/dang-ky-lop-tdnn/5/chon-nhom/', {'group_id': 12, 'ma_sv': '9999999999'})
        self.assertIn('/dangky/sv/2521050331/dot/5/chon-nhom/', p.call_args.args[0])   # không dùng MSSV gửi lên
        self.assertEqual(p.call_args.kwargs['json'], {'group_id': '12'})
        self.assertEqual(r['Location'], '/dang-ky-lop-tdnn/5/')

    def test_khong_co_trong_danh_sach(self):
        with mock.patch('gateway.dangky_views.requests.get',
                        return_value=resp(403, {'detail': 'Bạn không có trong danh sách sinh viên đã đóng tiền của đợt này.'})):
            r = self.client.get('/dang-ky-lop-tdnn/5/')
        self.assertEqual(r['Location'], '/dang-ky-lop-tdnn/')

    def test_si_so_chi_sau_khi_mo_dung_dot(self):
        self.assertEqual(self.client.get('/dang-ky-lop-tdnn/5/si-so/').status_code, 403)
        sv = {'campaign': DOT, 'is_open': True, 'groups': NHOM, 'week': TUAN,
              'student': {'id': 1, 'student_code': '2521050331', 'full_name': 'A', 'date_of_birth': '2007-12-11', 'group_id': 11, 'group_code': '01'}}
        with mock.patch('gateway.dangky_views.requests.get', return_value=resp(200, sv)):
            self.client.get('/dang-ky-lop-tdnn/5/')
        with mock.patch('gateway.dangky_views.requests.get', return_value=resp(200, {'groups': [{'group_id': 11, 'registered': 27}],
                                                                                     'status': 'OPEN', 'student_total': 58})):
            d = self.client.get('/dang-ky-lop-tdnn/5/si-so/').json()
        self.assertEqual(d['groups'][0]['registered'], 27)
        self.assertNotIn('student_total', d)

    def test_mot_dot_dang_mo_vao_thang(self):
        with mock.patch('gateway.dangky_views.requests.get', return_value=resp(200, [dict(DOT, is_open=True, group_code='01')])):
            r = self.client.get('/dang-ky-lop-tdnn/')
        self.assertEqual(r['Location'], '/dang-ky-lop-tdnn/5/')
