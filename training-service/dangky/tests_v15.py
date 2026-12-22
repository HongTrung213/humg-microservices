"""Kiểm thử phần nâng cấp V15: đợt phân hình thức học, nhập danh sách phẳng, sửa nhóm và lịch, thêm thủ công, gỡ nhóm.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test dangky"""
import json
from datetime import date
from unittest.mock import patch

import pandas as pd
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from . import group_editor
from .excel_import import parse_students, parse_timetable
from .models import Campaign, ClassSchedule, Registration
from .services import RegistrationError, register_or_change, sync_student_roster, sync_timetable_rows, toggle_campaign
from .tests import bearer, xlsx


def tkb_hinh_thuc():
    rows = [['NH', 'Số SV', 'Thứ', 'Tiết BĐ', 'Số tiết', 'Phòng', 'Hình thức', 'Khung giờ', 'Thời gian học'],
            ['01', 2, 2, 1, 3, 'C401', 'Trực tiếp', '7h00-9h30', '05/01/2027 - 28/02/2027'],
            ['02', 2, 3, 1, 3, 'C402', 'Trực tiếp', '7h00-9h30', '06/01/2027 - 28/02/2027'],
            ['11', 2, 'CN', 11, 3, 'Online', 'Online', '12h30-14h30', '10/01/2027 - 28/02/2027']]
    return xlsx(rows, 'TKB_hinh_thuc.xlsx')


def ds_phang(rows=None):
    rows = rows or [['2391050001', 'Nguyễn Văn An', 'K68', '0912345678', 'Trực tiếp'],
                    ['2391050002', 'Trần Thị Bình', 'K68', '0912345679', 'Trực tiếp'],
                    ['2391040012', 'Lê Minh Châu', 'K69', '0912345670', 'Online']]
    return xlsx([['MSSV', 'Họ và tên', 'Khóa', 'SĐT', 'Hình thức học', 'Học phí', 'Bảo lưu']] +
                [r + ['Đã nộp', ''] for r in rows], 'Danh_sach.xlsx')


class ParserV15Tests(SimpleTestCase):
    def parse(self, sheets):
        with patch('dangky.excel_import._read_all', return_value={t: pd.DataFrame(v) for t, v in sheets.items()}):
            return parse_students('input.xlsx')

    def test_hai_sheet_chuyen_biet(self):
        header = ['Mã\nSinh viên', 'Họ và tên', '', 'Khóa học', 'Số điện thoại']
        rows = self.parse({'TH DS ĐĂNG KÝ': [header, ['0000000999', 'Bỏ qua']],
                           'Học trực tiếp': [header, ['0000000123', 'Test', 'A', 'K70', '0912345678']],
                           'Học trực tuyến': [header, ['0000000124', 'Test', 'B', 'K70', 0]]})
        self.assertEqual([s['learning_mode'] for s in rows], ['OFFLINE', 'ONLINE'])
        self.assertEqual(rows[0]['full_name'], 'Test A')
        self.assertEqual(rows[1]['phone'], '')

    def test_mot_sheet_chung_va_trung_mssv(self):
        header = ['Hình thức học', 'SĐT', 'MSSV', 'Họ và tên']
        one = ['Trực tiếp', 912345678, '0000000123', 'Test A']
        two = [' online\xa0', '+84912345679', '0000000124', 'Test B']
        rows = self.parse({'Danh sách': [header, one, two, one]})
        self.assertEqual([s['phone'] for s in rows], ['0912345678', '0912345679'])
        with self.assertRaisesRegex(ValueError, 'trùng MSSV'):
            self.parse({'Data': [header, one, ['ONLINE', *one[1:]]]})

    def test_tkb_co_hinh_thuc_va_chu_nhat(self):
        sheets = {'TKB môn học': pd.DataFrame([
            ['NH', 'Số SV', 'Thứ', 'Tiết BĐ', 'Số tiết', 'Hình thức', 'Thời gian học'],
            ['11', 35, 'CN', 11, 3, 'Online', '10/01/2027 - 28/02/2027']])}
        with patch('dangky.excel_import._read_all', return_value=sheets):
            g = parse_timetable('test.xlsx')[0]
        self.assertEqual((g['learning_mode'], g['schedules'][0]['day_of_week']), ('ONLINE', 8))


class NghiepVuV15Tests(TestCase):
    def setUp(self):
        self.c = Campaign.objects.create(name='CĐR Tin học', status='CLOSED')
        sync_timetable_rows(self.c, parse_timetable(tkb_hinh_thuc()))
        sync_student_roster(self.c, parse_students(ds_phang()))
        self.c.refresh_from_db()
        self.g1, self.g2, self.g11 = (self.c.groups.get(group_code=k) for k in ('01', '02', '11'))
        self.an, self.binh, self.chau = (self.c.students.get(student_code=k)
                                         for k in ('2391050001', '2391050002', '2391040012'))

    def test_tkb_hinh_thuc_tao_dot_phan_hinh_thuc(self):
        self.assertTrue(self.c.mode_based)
        self.assertEqual((self.g1.learning_mode, self.g11.learning_mode), ('OFFLINE', 'ONLINE'))
        self.assertEqual(self.g11.schedules.get().time_label, '12h30-14h30')
        self.assertEqual((self.an.phone, self.an.cohort, self.an.tuition), ('0912345678', 'K68', 'Đã nộp'))
        self.assertFalse(Registration.objects.exists())          # danh sách phẳng: chưa giữ chỗ

    def test_sinh_vien_chi_chon_khi_mo_va_dung_hinh_thuc_khong_vuot_si_so(self):
        with self.assertRaisesRegex(RegistrationError, 'chưa mở'):
            register_or_change(self.an, self.g1.id)
        toggle_campaign(self.c)
        with self.assertRaises(RegistrationError):
            register_or_change(self.an, self.g11.id)             # khác hình thức
        register_or_change(self.an, self.g1.id)
        register_or_change(self.binh, self.g1.id)
        self.g1.capacity = 2
        self.g1.save()
        third = self.c.students.create(student_code='2391050003', full_name='SV C', learning_mode='OFFLINE')
        with self.assertRaisesRegex(RegistrationError, 'đủ sĩ số'):
            register_or_change(third, self.g1.id)

    def test_can_bo_xep_khi_da_dong_va_go_nhom(self):
        reg, kq = register_or_change(self.chau, self.g11.id, source='STAFF', changed_by='canbo')
        self.assertEqual((kq['action'], reg.source), ('created', 'STAFF'))
        from .services import unassign
        self.assertEqual(unassign(self.c, self.chau, self.g11.id), '11')
        self.assertFalse(Registration.objects.filter(student=self.chau).exists())
        self.assertTrue(self.c.students.filter(pk=self.chau.pk).exists())

    def test_mo_dot_can_lich_cho_nhom_hoat_dong(self):
        self.g2.schedules.all().delete()
        with self.assertRaisesRegex(RegistrationError, 'lịch'):
            toggle_campaign(self.c)

    def test_nap_lai_danh_sach_giu_ho_so_ngoai_file(self):
        s = sync_student_roster(self.c, parse_students(ds_phang([['2391050001', 'Nguyễn Văn An', 'K68',
                                                                 '0987654321', 'Trực tiếp']])))
        self.assertEqual((s['created'], s['updated']), (0, 1))
        self.assertEqual(self.c.students.count(), 3)
        self.an.refresh_from_db()
        self.assertEqual(self.an.phone, '0987654321')


class GroupEditorTests(TestCase):
    def setUp(self):
        self.c = Campaign.objects.create(name='Đợt', mode_based=True, status='OPEN')
        self.g = self.c.groups.create(group_code='01', capacity=2, learning_mode='OFFLINE')
        ClassSchedule.objects.create(group=self.g, day_of_week=2, start_period=1, number_of_periods=3, room='C401',
                                     start_date=date(2027, 1, 4), end_date=date(2027, 2, 22))
        self.st = self.c.students.create(student_code='2391050001', full_name='SV A', learning_mode='OFFLINE')
        Registration.objects.create(student=self.st, group=self.g)

    def lesson(self, **kw):
        return {'time_label': '', 'day_of_week': 2, 'start_period': 1, 'number_of_periods': 3, 'room': 'C401',
                'start_date': '2027-01-04', 'end_date': '2027-02-22', **kw}

    def data(self, **kw):
        self.g.refresh_from_db()
        st = group_editor.state(self.g)
        return {'action': 'edit', 'version': st['version'], 'group_code': '01', 'capacity': 2, 'active': '1',
                'learning_mode': 'OFFLINE', 'subject_name': '', 'subject_code': '',
                'lessons': json.dumps([self.lesson()]), **kw}

    def test_khong_giam_si_so_duoi_so_da_dang_ky_va_khong_tat_nhom_co_sv(self):
        b = self.c.students.create(student_code='2391050002', full_name='SV B', learning_mode='OFFLINE')
        Registration.objects.create(student=b, group=self.g)
        with self.assertRaisesRegex(group_editor.EditorError, 'giảm sĩ số'):
            group_editor.apply(self.c.pk, self.data(capacity=1), self.g.pk)
        with self.assertRaisesRegex(group_editor.EditorError, 'dự phòng'):
            group_editor.apply(self.c.pk, self.data(active='0'), self.g.pk)
        with self.assertRaisesRegex(group_editor.EditorError, 'hình thức'):
            group_editor.apply(self.c.pk, self.data(learning_mode='ONLINE'), self.g.pk)

    def test_doi_lich_nhom_co_sv_can_xac_nhan_va_kiem_tra_trung_tiet(self):
        two = json.dumps([self.lesson(), self.lesson(day_of_week=5, start_date='2027-01-07')])
        with self.assertRaises(group_editor.EditorError) as e:
            group_editor.apply(self.c.pk, self.data(lessons=two), self.g.pk)
        self.assertTrue(e.exception.extra.get('confirm_schedule'))
        msg, _ = group_editor.apply(self.c.pk, self.data(lessons=two, confirm_schedule='yes'), self.g.pk)
        self.assertEqual(self.g.schedules.count(), 2)
        trung = json.dumps([self.lesson(), self.lesson(start_period=2)])
        with self.assertRaisesRegex(group_editor.EditorError, 'trùng tiết'):
            group_editor.apply(self.c.pk, self.data(lessons=trung, confirm_schedule='yes'), self.g.pk)

    def test_phien_ban_cu_bi_tu_choi_tao_sao_chep_xoa(self):
        old = self.data()
        group_editor.apply(self.c.pk, {**self.data(), 'subject_name': 'Mới'}, self.g.pk)
        with self.assertRaises(group_editor.EditorError) as e:
            group_editor.apply(self.c.pk, old, self.g.pk)
        self.assertEqual(e.exception.status, 409)
        with self.assertRaisesRegex(group_editor.EditorError, 'đã có'):
            group_editor.apply(self.c.pk, {**self.data(action='copy'), 'group_code': '1'}, self.g.pk)
        msg, out = group_editor.apply(self.c.pk, {**self.data(action='copy'), 'group_code': '02'}, self.g.pk)
        moi = self.c.groups.get(pk=out['id'])
        self.assertEqual((moi.registrations.count(), moi.schedules.count()), (0, 1))
        with self.assertRaisesRegex(group_editor.EditorError, 'đang có sinh viên'):
            group_editor.apply(self.c.pk, {'action': 'delete', 'version': group_editor.state(self.g)['version'],
                                           'confirm_delete': 'yes'}, self.g.pk)
        group_editor.apply(self.c.pk, {'action': 'delete', 'version': group_editor.state(moi)['version'],
                                       'confirm_delete': 'yes'}, moi.pk)
        self.assertFalse(self.c.groups.filter(pk=moi.pk).exists())
        msg, out = group_editor.apply(self.c.pk, {'action': 'create', 'group_code': '03', 'capacity': 30,
                                                  'active': '0', 'learning_mode': 'ONLINE', 'lessons': '[]'})
        self.assertFalse(self.c.groups.get(pk=out['id']).active)   # nhóm dự phòng được chưa có lịch


class ApiV15Tests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.credentials(HTTP_AUTHORIZATION=bearer('staff', 'nv.trung'))
        r = self.api.post('/api/dangky/dot/', {'name': 'CĐR TH', 'timetable_file': tkb_hinh_thuc()}, format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        self.did = r.json()['id']
        r = self.api.post(f'/api/dangky/dot/{self.did}/import-sinh-vien/', {'file': ds_phang()}, format='multipart')
        self.assertEqual(r.status_code, 200, r.content)

    def test_chi_tiet_co_thong_ke_hinh_thuc_va_truong_moi(self):
        d = self.api.get(f'/api/dangky/dot/{self.did}/').json()
        self.assertTrue(d['campaign']['mode_based'])
        self.assertEqual([(m['mode'], m['total'], m['groups']) for m in d['modes']],
                         [('OFFLINE', 2, 2), ('ONLINE', 1, 1)])
        an = next(s for s in d['students'] if s['student_code'] == '2391050001')
        self.assertEqual((an['phone'], an['learning_mode_label'], an['tuition']), ('0912345678', 'Trực tiếp', 'Đã nộp'))

    def test_them_thu_cong_go_nhom_va_sinh_vien_chi_thay_nhom_cung_hinh_thuc(self):
        r = self.api.post(f'/api/dangky/dot/{self.did}/sinh-vien/', {'student_code': '123', 'full_name': 'X',
                                                                      'learning_mode': 'OFFLINE'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.api.post(f'/api/dangky/dot/{self.did}/sinh-vien/', {
            'student_code': '2391050009', 'full_name': '  Phạm  Văn   Dũng ', 'learning_mode': 'ONLINE',
            'phone': '912345611'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        sid = r.json()['id']
        self.assertEqual(self.api.post(f'/api/dangky/dot/{self.did}/mo-dong/').json()['status'], 'OPEN')
        d = self.api.get(f'/api/dangky/sv/2391050009/dot/{self.did}/').json()
        self.assertEqual([g['group_code'] for g in d['groups']], ['11'])
        gid = d['groups'][0]['id']
        r = self.api.post(f'/api/dangky/sv/2391050009/dot/{self.did}/chon-nhom/', {'group_id': gid}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        r = self.api.post(f'/api/dangky/dot/{self.did}/sinh-vien/{sid}/go-nhom/', {'group_id': gid}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(Registration.objects.filter(student_id=sid).exists())

    def test_can_bo_xep_nhom_sau_khi_dong(self):
        d = self.api.get(f'/api/dangky/dot/{self.did}/').json()
        sid = next(s['id'] for s in d['students'] if s['student_code'] == '2391050002')
        g01 = next(g['id'] for g in d['groups'] if g['group_code'] == '01')
        g11 = next(g['id'] for g in d['groups'] if g['group_code'] == '11')
        r = self.api.post(f'/api/dangky/dot/{self.did}/sinh-vien/{sid}/doi-nhom/', {'group_id': g11}, format='json')
        self.assertEqual(r.status_code, 400)                      # khác hình thức
        r = self.api.post(f'/api/dangky/dot/{self.did}/sinh-vien/{sid}/doi-nhom/', {'group_id': g01}, format='json')
        self.assertEqual(r.status_code, 200, r.content)

    def test_editor_qua_api(self):
        d = self.api.get(f'/api/dangky/dot/{self.did}/').json()
        g01 = next(g['id'] for g in d['groups'] if g['group_code'] == '01')
        st = self.api.get(f'/api/dangky/dot/{self.did}/nhom/{g01}/editor/').json()
        self.assertEqual(st['lessons'][0]['room'], 'C401')
        r = self.api.post(f'/api/dangky/dot/{self.did}/nhom/{g01}/editor/', {
            **{k: st[k] for k in ('group_code', 'subject_name', 'subject_code', 'learning_mode', 'version')},
            'action': 'edit', 'capacity': 30, 'active': '1', 'lessons': json.dumps(st['lessons'])}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        r = self.api.post(f'/api/dangky/dot/{self.did}/nhom/{g01}/editor/', {
            **{k: st[k] for k in ('group_code', 'subject_name', 'subject_code', 'learning_mode', 'version')},
            'action': 'edit', 'capacity': 31, 'active': '1', 'lessons': json.dumps(st['lessons'])}, format='json')
        self.assertEqual(r.status_code, 409)                      # phiên bản cũ
