"""API đăng ký lớp theo đợt (TATC / TĐNN / phân lớp bồi dưỡng CĐR) – bản V15.

- /api/dangky/dot/...          : cán bộ Trung tâm (admin, staff) qua Gateway – tạo đợt, import TKB + DS đã đóng tiền,
                                 mở/đóng, đổi nhóm hộ, sửa sĩ số / lịch, xuất danh sách lớp.
- /api/dangky/sv/<mssv>/...     : Gateway gọi bằng token dịch vụ thay mặt sinh viên ĐÃ ĐĂNG NHẬP; Gateway tự lấy MSSV
                                 từ tài khoản (không nhận MSSV do người dùng gõ) nên sinh viên chỉ thấy dữ liệu của mình.
"""
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from . import de_xuat, export, export_diem_danh, group_editor, logic, ngay_nghi
from .excel_import import parse_students, parse_timetable
from .models import Campaign, CampaignStudent, ClassGroup, ClassSchedule, Holiday, Registration, StudentRequest
from .modes import LearningMode, phone_for
from .services import (RegistrationError, campaign_is_open, group_snapshot, mode_summary, register_or_change,
                       sync_campaign_status, sync_student_roster, sync_timetable_rows, toggle_campaign, unassign)

MAX_UPLOAD_MB = 10
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class CanBoTrungTam(BasePermission):
    """Chỉ cán bộ Trung tâm (admin, staff) và Gateway (token dịch vụ). Dữ liệu có ngày sinh sinh viên nên
    CVHT / khoa / phòng ban không xem qua API này."""
    message = 'Chỉ cán bộ Trung tâm được thao tác đăng ký lớp TĐNN.'

    def has_permission(self, request, view):
        return (getattr(getattr(request, 'user', None), 'role', '') or '') in ('admin', 'staff', 'service')


def _loi(msg, status=400):
    return Response({'detail': str(msg)}, status=status)


def _ten(request):
    u = getattr(request, 'user', None)
    return '' if getattr(u, 'is_service', False) else (getattr(u, 'username', '') or '')


def _file(request, key='file'):
    f = request.FILES.get(key)
    if not f:
        raise ValueError('Chưa chọn file Excel.')
    if not (f.name or '').lower().endswith(('.xls', '.xlsx')):
        raise ValueError('Chỉ hỗ trợ file .xls hoặc .xlsx.')
    if f.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f'File vượt quá {MAX_UPLOAD_MB} MB.')
    return f


def _dt(value):
    if not value:
        return None
    d = parse_datetime(str(value))
    if d is None:
        raise ValueError(f'Thời gian không hợp lệ: {value}')
    return timezone.make_aware(d) if timezone.is_naive(d) else d


def _thong_tin_dot(campaign, data):
    for f in ('name', 'semester', 'academic_year'):
        if f in data:
            setattr(campaign, f, (data.get(f) or '').strip())
    if not campaign.name:
        raise ValueError('Vui lòng nhập tên đợt.')
    if 'start_at' in data:
        campaign.start_at = _dt(data.get('start_at'))
    if 'end_at' in data:
        campaign.end_at = _dt(data.get('end_at'))
    if campaign.start_at and campaign.end_at and campaign.end_at <= campaign.start_at:
        raise ValueError('Thời gian đóng phải sau thời gian mở đăng ký.')


def _dot(campaign_id):
    return sync_campaign_status(get_object_or_404(Campaign, pk=campaign_id))


# ====================================================================== CÁN BỘ
@api_view(['GET', 'POST'])
@permission_classes([CanBoTrungTam])
def dot_list(request):
    if request.method == 'POST':
        """Bước 1: thông tin đợt + file TKB -> đợt ở trạng thái Nháp với các Nhóm / sĩ số / lịch học."""
        try:
            parsed = parse_timetable(_file(request, 'timetable_file'))
            with transaction.atomic():
                c = Campaign(status=Campaign.Status.DRAFT, created_by=_ten(request))
                _thong_tin_dot(c, request.data)
                c.save()
                stats = sync_timetable_rows(c, parsed)
        except Exception as exc:      # lỗi đọc file / dữ liệu -> báo nguyên văn cho cán bộ
            return _loi(f'Không tạo được đợt / TKB: {exc}')
        kieu = ' (phân hình thức trực tiếp / trực tuyến)' if stats.get('mode_based') else ''
        return Response({'id': c.id, 'message': f"Bước 1 hoàn tất: đã tạo đợt{kieu} với {stats['group_total']} nhóm, "
                                               f"{stats['total_capacity']} chỗ. Tiếp theo tải danh sách sinh viên.",
                         'stats': stats}, status=201)
    rows = []
    for c in Campaign.objects.annotate(
            student_total=Count('students', distinct=True),
            registered_total=Count('students__registration', distinct=True),
            group_total=Count('groups', distinct=True)).order_by('-id'):
        sync_campaign_status(c)
        rows.append({**logic.campaign_dict(c), 'student_total': c.student_total,
                     'registered_total': c.registered_total, 'group_total': c.group_total})
    return Response(rows)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([CanBoTrungTam])
def dot_detail(request, campaign_id):
    c = _dot(campaign_id)
    if request.method == 'PATCH':
        if c.status == Campaign.Status.OPEN:
            return _loi('Hãy đóng đăng ký trước khi sửa thông tin đợt.')
        try:
            _thong_tin_dot(c, request.data)
        except ValueError as exc:
            return _loi(exc)
        c.save()
        return Response({'message': 'Đã cập nhật thông tin đợt.', **logic.campaign_dict(c)})
    if request.method == 'DELETE':
        if c.status == Campaign.Status.OPEN:
            return _loi('Hãy đóng đăng ký trước khi xoá đợt.')
        name = c.name
        with transaction.atomic():   # Registration.group = PROTECT -> xoá kết quả đăng ký trước, rồi cascade đợt
            regs = Registration.objects.filter(Q(student__campaign=c) | Q(group__campaign=c)).distinct()
            n = regs.count()
            regs.delete()
            c.delete()
        return Response({'message': f'Đã xoá đợt {name} và {n} kết quả đăng ký liên quan.'})

    groups, group_dicts = logic.campaign_groups(c, with_students=True)
    deferred = de_xuat.deferred_ids(c)
    pending = {r.student_id: r.summary for r in StudentRequest.objects.filter(
        student__campaign=c, status=StudentRequest.Status.PENDING)}
    students = []
    for st in c.students.select_related('registration__group').order_by('student_code'):
        try:
            reg = st.registration
        except Registration.DoesNotExist:
            reg = None
        d = logic.student_dict(st, reg.group.group_code if reg else None, reg.group_id if reg else None)
        d['deferred'] = st.pk in deferred
        d['deferred_reason'] = deferred.get(st.pk, '')
        d['pending_request'] = pending.get(st.pk, '')
        students.append(d)
    stats = logic.campaign_stats(c, group_dicts)
    stats['deferred_total'] = len(deferred)
    stats['pending_requests'] = len(pending)
    week = logic.build_week(groups, request.query_params.get('tuan'))
    return Response({'campaign': logic.campaign_dict(c), 'editable': logic.is_editable(c),
                     'is_open': campaign_is_open(c), 'stats': stats,
                     'modes': mode_summary(c) if c.mode_based else [],
                     'groups': group_dicts, 'students': students, 'week': week,
                     'holiday_ranges': ngay_nghi.ranges(timezone.localdate())})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def import_sinh_vien(request, campaign_id):
    """Bước 2 / import lại DanhsachTATC: sinh viên đã đóng tiền + Nhóm ban đầu."""
    c = _dot(campaign_id)
    if c.status == Campaign.Status.OPEN:
        return _loi('Đóng đăng ký trước khi import lại danh sách sinh viên.')
    try:
        rows = parse_students(_file(request))
        s = sync_student_roster(c, rows)
    except Exception as exc:
        return _loi(f'Không import được danh sách sinh viên: {exc}')
    msg = f"Đã đồng bộ {s['rows']} sinh viên: {s['created']} mới, {s['updated']} cập nhật"
    msg += f", {s['assigned']} được gán nhóm." if not c.mode_based else '.'
    if s.get('retained'):
        msg += f" Giữ {s['retained']} SV không còn trong file vì đang có nguyện vọng."
    warnings = list(s.get('warnings') or []) + list(getattr(rows, 'warnings', []) or [])
    warnings = list(dict.fromkeys(warnings))
    return Response({'message': msg, 'stats': s, 'warnings': warnings[:30], 'warning_total': len(warnings)})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def import_tkb(request, campaign_id):
    c = _dot(campaign_id)
    if c.status == Campaign.Status.OPEN:
        return _loi('Đóng đăng ký trước khi import lại TKB.')
    try:
        parsed = parse_timetable(_file(request))
        s = sync_timetable_rows(c, parsed)
    except Exception as exc:
        return _loi(f'Không import được TKB: {exc}')
    return Response({'message': f"Đã đồng bộ TKB: {s['group_total']} nhóm, {s['total_capacity']} chỗ. "
                                "Nguyện vọng hiện tại của sinh viên được giữ nguyên.", 'stats': s})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def mo_dong(request, campaign_id):
    c = _dot(campaign_id)
    try:
        msg = toggle_campaign(c)
    except RegistrationError as exc:
        return _loi(exc)
    c.refresh_from_db()
    return Response({'message': msg, 'status': c.status})


def _ma_sv_hop_le(code):
    code = ''.join((code or '').split())
    if not (code.isascii() and code.isdigit() and 8 <= len(code) <= 15 and code.strip('0')):
        raise ValueError('Nhập MSSV gồm 8–15 chữ số như trong file Excel.')
    return code


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def them_sinh_vien(request, campaign_id):
    """Thêm một sinh viên thủ công (V15), cả khi đợt đang mở. Đợt phân hình thức: hồ sơ mới chưa giữ chỗ, sinh viên
    tự chọn nhóm. Đợt cũ: chọn luôn nhóm học."""
    d = request.data
    with transaction.atomic():
        c = Campaign.objects.select_for_update().get(pk=campaign_id)
        if c.phan_lop_xong:
            return _loi('Đợt đã kết thúc phân lớp.')
        try:
            code = _ma_sv_hop_le(d.get('student_code'))
        except ValueError as exc:
            return _loi(exc)
        if c.students.filter(student_code=code).exists():
            return _loi('MSSV đã có trong đợt. Hãy dùng nút Sửa để cập nhật hồ sơ.')
        name = ' '.join((d.get('full_name') or '').split())
        if not name:
            return _loi('Nhập họ và tên.')
        st = CampaignStudent(campaign=c, student_code=code, full_name=name[:255],
                             administrative_class=(d.get('administrative_class') or '').strip()[:100],
                             note=(d.get('note') or '').strip()[:255], cohort=(d.get('cohort') or '').strip()[:50])
        group = None
        if c.mode_based:
            mode = d.get('learning_mode') or ''
            if mode not in LearningMode.values:
                return _loi('Chọn hình thức học.')
            if not c.groups.filter(active=True, learning_mode=mode).exists():
                return _loi('Đợt này chưa có nhóm hoạt động cho hình thức đã chọn.')
            st.learning_mode = mode
            if d.get('phone'):
                st.phone = phone_for(d.get('phone'))
                if not st.phone:
                    return _loi('Số điện thoại không hợp lệ.')
        else:
            try:
                st.date_of_birth = logic.parse_date(d.get('date_of_birth'))
            except ValueError as exc:
                return _loi(exc)
            if not st.date_of_birth:
                return _loi('Đợt cũ cần ngày sinh.')
            group = c.groups.filter(pk=d.get('group_id') or 0, active=True, learning_mode='').first()
            if not group:
                return _loi('Chọn nhóm học.')
        st.save()
        if group:
            Registration.objects.create(student=st, group=group, source='STAFF', changed_by=_ten(request))
    return Response({'message': f'Đã thêm {st.full_name} ({st.student_code})'
                                + (f' vào Nhóm {group.group_code}.' if group else '. Hồ sơ mới chưa giữ chỗ.'),
                     'id': st.id, 'student_code': st.student_code}, status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([CanBoTrungTam])
def sinh_vien_detail(request, campaign_id, student_id):
    c = get_object_or_404(Campaign, pk=campaign_id)
    st = get_object_or_404(CampaignStudent, pk=student_id, campaign=c)
    if request.method == 'DELETE':
        if c.phan_lop_xong:
            return _loi('Đợt đã kết thúc phân lớp.')
        code = st.student_code
        had = Registration.objects.filter(student=st).exists()
        from .boiduong import tra_ve_danh_sach_cho
        tra_ve_danh_sach_cho(st)          # đợt phân lớp CĐR: đăng ký trở lại danh sách chờ
        st.delete()
        return Response({'message': f'Đã xoá sinh viên {code} khỏi đợt.' + (' Nguyện vọng của sinh viên cũng đã được xoá.' if had else '')})
    d = request.data
    with transaction.atomic():
        c = Campaign.objects.select_for_update().get(pk=c.pk)
        st = CampaignStudent.objects.select_for_update().get(pk=st.pk)
        try:
            code = _ma_sv_hop_le(d.get('student_code') or st.student_code)
        except ValueError as exc:
            return _loi(exc)
        if code != st.student_code and CampaignStudent.objects.filter(campaign=c, student_code=code).exists():
            return _loi(f'MSSV {code} đã có trong đợt.')
        st.student_code = code
        for f in ('full_name', 'gender', 'administrative_class', 'hl', 'note', 'cohort', 'tuition', 'deferral'):
            if f in d:
                setattr(st, f, (d.get(f) or '').strip())
        if not st.full_name:
            return _loi('Họ tên không được để trống.')
        if c.mode_based:
            if 'phone' in d:
                raw = (d.get('phone') or '').strip()
                st.phone = phone_for(raw) if raw else ''
                if raw and not st.phone:
                    return _loi('Số điện thoại không hợp lệ.')
            mode = d.get('learning_mode') or st.learning_mode
            if mode not in LearningMode.values:
                return _loi('Chọn hình thức học.')
            if mode != st.learning_mode:
                if not c.groups.filter(active=True, learning_mode=mode).exists():
                    return _loi('Chưa có nhóm hoạt động cho hình thức này.')
                reg = Registration.objects.filter(student=st).first()
                if reg:
                    if d.get('release') != 'yes':
                        return _loi('Sinh viên đang có nhóm. Cần xác nhận hủy chỗ cũ khi chuyển hình thức học.')
                    reg.delete()
                st.learning_mode = mode
        else:
            try:
                dob = logic.parse_date(d.get('date_of_birth')) if d.get('date_of_birth') else st.date_of_birth
            except ValueError as exc:
                return _loi(exc)
            st.date_of_birth = dob
        st.save()
    return Response({'message': f'Đã cập nhật sinh viên {st.student_code}.'})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def go_nhom(request, campaign_id, student_id):
    """Gỡ sinh viên khỏi nhóm (V15): trả lại chỗ, giữ hồ sơ; sinh viên chọn lại khi đợt mở."""
    c = get_object_or_404(Campaign, pk=campaign_id)
    st = get_object_or_404(CampaignStudent, pk=student_id, campaign=c)
    try:
        code = unassign(c, st, request.data.get('group_id'))
    except RegistrationError as exc:
        return _loi(exc)
    return Response({'message': f'Đã gỡ {st.full_name} ({st.student_code}) khỏi Nhóm {code}. Hồ sơ vẫn thuộc đợt.'})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def doi_nhom(request, campaign_id, student_id):
    """Cán bộ xếp / đổi nhóm hộ sinh viên. Đợt cũ: chỉ khi đợt đang mở (như sinh viên tự đổi). Đợt phân hình thức:
    cả khi đợt đã đóng – để xếp những sinh viên chưa tự chọn; vẫn đúng hình thức và không vượt sĩ số."""
    c = _dot(campaign_id)
    st = get_object_or_404(CampaignStudent, pk=student_id, campaign=c)
    if not c.mode_based and not campaign_is_open(c):
        return _loi('Chỉ được đổi lớp khi đợt đăng ký đang mở.')
    try:
        reg, kq = register_or_change(st, int(request.data.get('group_id') or 0), source='STAFF', changed_by=_ten(request))
    except (ValueError, RegistrationError) as exc:
        return _loi(exc)
    new = reg.group.group_code
    msg = {'same': f'{st.full_name} đang ở Nhóm {new}.',
           'moved': f"Đã chuyển {st.full_name} từ Nhóm {kq['old']} sang Nhóm {new}.",
           'created': f'Đã xếp {st.full_name} vào Nhóm {new}.'}[kq['action']]
    return Response({'message': msg})


@api_view(['GET', 'POST'])
@permission_classes([CanBoTrungTam])
def nhom_editor(request, campaign_id, group_id=None):
    """Sửa nhóm và lịch (V15). GET: dữ liệu nhóm + phiên bản. POST: action create | edit | copy | delete."""
    c = get_object_or_404(Campaign, pk=campaign_id)
    if request.method == 'GET':
        if group_id is None:
            return _loi('Hãy gửi thông tin nhóm mới.', 405)
        g = get_object_or_404(ClassGroup, pk=group_id, campaign=c)
        return Response(group_editor.state(g))
    data = {k: request.data.get(k) for k in ('action', 'version', 'group_code', 'subject_name', 'subject_code',
                                              'capacity', 'active', 'learning_mode', 'lessons',
                                              'confirm_delete', 'confirm_schedule')}
    try:
        msg, out = group_editor.apply(c.pk, data, group_id)
    except group_editor.EditorError as exc:
        return Response({'detail': str(exc), **exc.extra}, status=exc.status)
    return Response({'message': msg, **out})


@api_view(['PATCH'])
@permission_classes([CanBoTrungTam])
def nhom_detail(request, campaign_id, group_id):
    c = _dot(campaign_id)
    g = get_object_or_404(ClassGroup, pk=group_id, campaign=c)
    if c.status == Campaign.Status.OPEN:
        return _loi('Đóng đăng ký trước khi sửa cấu hình lớp.')
    try:
        cap = int(request.data.get('capacity'))
        if cap <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return _loi('Sĩ số kế hoạch phải là số nguyên dương.')
    g.capacity = cap
    g.save(update_fields=['capacity'])
    n = g.registrations.count()
    return Response({'message': f'Đã cập nhật sĩ số kế hoạch Nhóm {g.group_code} = {cap}.'
                                + (f' Lớp đang vượt kế hoạch {n - cap} SV.' if n > cap else '')})


def _lich_tu_du_lieu(d):
    try:
        day, sp, n = int(d.get('day_of_week')), int(d.get('start_period')), int(d.get('number_of_periods'))
    except (TypeError, ValueError):
        raise ValueError('Thứ, tiết bắt đầu, số tiết phải là số.')
    if not 2 <= day <= 8:
        raise ValueError('Thứ phải từ 2 đến 8 (8 = Chủ nhật).')
    if not (1 <= sp <= 13 and 1 <= n <= 13) or sp + n - 1 > 13:
        raise ValueError('Buổi học phải nằm trong tiết 1–13.')
    sd, ed = logic.parse_date(d.get('start_date')), logic.parse_date(d.get('end_date'))
    if not sd or not ed:
        raise ValueError('Cần nhập Từ ngày và Đến ngày.')
    if ed < sd:
        raise ValueError('Ngày kết thúc phải từ ngày bắt đầu trở đi.')
    return {'day_of_week': day, 'start_period': sp, 'number_of_periods': n, 'room': (d.get('room') or '').strip()[:100],
            'time_label': (d.get('time_label') or '').strip()[:60], 'start_date': sd, 'end_date': ed}


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def lich_them(request, campaign_id, group_id):
    c = _dot(campaign_id)
    g = get_object_or_404(ClassGroup, pk=group_id, campaign=c)
    if c.status == Campaign.Status.OPEN:
        return _loi('Đóng đăng ký trước khi sửa lịch lớp.')
    try:
        ClassSchedule.objects.create(group=g, **_lich_tu_du_lieu(request.data))
    except ValueError as exc:
        return _loi(f'Lịch học không hợp lệ: {exc}')
    return Response({'message': f'Đã thêm lịch cho Nhóm {g.group_code}.'}, status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([CanBoTrungTam])
def lich_detail(request, campaign_id, group_id, schedule_id):
    c = _dot(campaign_id)
    g = get_object_or_404(ClassGroup, pk=group_id, campaign=c)
    s = get_object_or_404(ClassSchedule, pk=schedule_id, group=g)
    if c.status == Campaign.Status.OPEN:
        return _loi('Đóng đăng ký trước khi sửa lịch lớp.')
    if request.method == 'DELETE':
        s.delete()
        return Response({'message': f'Đã xoá một buổi học của Nhóm {g.group_code}.'})
    try:
        for k, v in _lich_tu_du_lieu(request.data).items():
            setattr(s, k, v)
    except ValueError as exc:
        return _loi(f'Lịch học không hợp lệ: {exc}')
    s.save()
    return Response({'message': f'Đã cập nhật lịch Nhóm {g.group_code}.'})


def _xlsx(data, filename):
    resp = HttpResponse(data, content_type=XLSX)
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat_dot(request, campaign_id):
    c = get_object_or_404(Campaign, pk=campaign_id)
    if request.query_params.get('mau') == 'cu':      # mẫu DanhsachTATC cũ (có ngày sinh, phái, mã lớp, HL)
        return _xlsx(export.export_campaign(c), f'DanhSachDangKy_{c.id}_mau_cu.xlsx')
    return _xlsx(export_diem_danh.to_bytes(export_diem_danh.campaign_workbook(c)), f'DanhSachDangKy_{c.id}.xlsx')


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat_nhom(request, campaign_id, group_id):
    c = get_object_or_404(Campaign, pk=campaign_id)
    g = get_object_or_404(ClassGroup.objects.prefetch_related('registrations__student', 'schedules'), pk=group_id, campaign=c)
    if request.query_params.get('mau') == 'cu':
        return _xlsx(export.export_group(c, g), f'Danhsach_{c.id}_Nhom_{g.group_code}_mau_cu.xlsx')
    return _xlsx(export_diem_danh.to_bytes(export_diem_danh.group_workbook(c, g)), f'DiemDanh_{c.id}_Nhom_{g.group_code}.xlsx')


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def si_so(request, campaign_id):
    """Sĩ số hiện tại của các nhóm – trang quản trị và trang sinh viên hỏi lại vài giây một lần."""
    c = get_object_or_404(Campaign, pk=campaign_id)
    groups = c.groups.select_related('campaign').annotate(n=Count('registrations')).order_by('group_code')
    snaps = [group_snapshot(g, g.n) for g in groups]
    total = sum(s['registered'] for s in snaps)
    students = c.students.count()
    return Response({'groups': snaps, 'registered_total': total, 'student_total': students,
                     'unregistered_total': max(students - total, 0), 'status': sync_campaign_status(c).status,
                     'at': timezone.now().isoformat()})


# ====================================================================== SINH VIÊN (qua Gateway)
def _dot_cua_sv(campaign, ma_sv):
    return CampaignStudent.objects.filter(campaign=campaign, student_code=ma_sv).first()


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def sv_dot_list(request, ma_sv):
    """Các đợt có MSSV trong danh sách đã đóng tiền (bỏ đợt Nháp)."""
    out = []
    qs = (CampaignStudent.objects.filter(student_code=ma_sv).exclude(campaign__status=Campaign.Status.DRAFT)
          .select_related('campaign').order_by('-campaign_id'))
    for st in qs:
        c = sync_campaign_status(st.campaign)
        try:
            reg = st.registration
        except Registration.DoesNotExist:
            reg = None
        out.append({**logic.campaign_dict(c), 'is_open': campaign_is_open(c),
                    'group_code': reg.group.group_code if reg else None})
    return Response(out)


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def sv_dot_detail(request, ma_sv, campaign_id):
    c = _dot(campaign_id)
    if c.status == Campaign.Status.DRAFT:
        return _loi('Đợt đăng ký chưa được mở.', 404)
    st = _dot_cua_sv(c, ma_sv)
    if not st:
        return _loi('Bạn không có trong danh sách sinh viên đã đóng tiền của đợt này.', 403)
    groups, group_dicts = logic.campaign_groups(c, only_active=True)
    if c.mode_based:      # V15: sinh viên chỉ thấy nhóm cùng hình thức học đang hoạt động
        groups = [g for g in groups if g.learning_mode == st.learning_mode]
        group_dicts = [g for g in group_dicts if g['learning_mode'] == st.learning_mode]
    reg = Registration.objects.filter(student=st).select_related('group').first()
    mine = [g for g in groups if reg and g.id == reg.group_id]      # lịch tuần: chỉ nhóm của mình
    return Response({'campaign': logic.campaign_dict(c), 'is_open': campaign_is_open(c),
                     'student': logic.student_dict(st, reg.group.group_code if reg else None, reg.group_id if reg else None),
                     'groups': group_dicts, 'week': logic.build_week(mine, request.query_params.get('tuan')),
                     **de_xuat.student_state(c, st)})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sv_chon_nhom(request, ma_sv, campaign_id):
    c = _dot(campaign_id)
    st = _dot_cua_sv(c, ma_sv)
    if not st:
        return _loi('Bạn không có trong danh sách sinh viên đã đóng tiền của đợt này.', 403)
    if not campaign_is_open(c):
        return _loi('Đợt đăng ký đã đóng, bạn không thể thay đổi nguyện vọng.')
    if c.mode_based and not st.learning_mode:
        return _loi('Hồ sơ của bạn chưa có hình thức học. Vui lòng liên hệ Trung tâm.')
    try:
        reg, kq = register_or_change(st, int(request.data.get('group_id') or 0), source='STUDENT', changed_by=ma_sv)
    except (ValueError, RegistrationError) as exc:
        return _loi(exc)
    new = reg.group.group_code
    msg = {'same': f'Bạn đang ở Nhóm {new}.',
           'moved': f"Đã đổi nguyện vọng từ Nhóm {kq['old']} sang Nhóm {new}.",
           'created': f'Đã đăng ký Nhóm {new}.'}[kq['action']]
    return Response({'message': msg, 'group_code': new, 'action': kq['action']})



# ====================================================================== V16: NGÀY NGHỈ (cán bộ)
@api_view(['GET', 'POST'])
@permission_classes([CanBoTrungTam])
def ngay_nghi_list(request):
    if request.method == 'POST':
        try:
            name, start, end, note = ngay_nghi.clean(request.data)
        except ValueError as exc:
            return _loi(exc)
        h = Holiday.objects.create(name=name, start_date=start, end_date=end, note=note,
                                   created_by=_ten(request) or str(request.data.get('nguoi_tao') or '')[:150])
        n = ngay_nghi.impact([h]).get(h.pk, {})
        msg = f'Đã thêm ngày nghỉ {h.name}.'
        if n.get('lesson_count'):
            msg += f" {n['lesson_count']} buổi học của {n['group_count']} nhóm được ẩn khỏi lịch tuần."
        return Response({'message': msg, **ngay_nghi.holiday_dict(h)}, status=201)
    holidays = list(Holiday.objects.order_by('-start_date', '-end_date'))
    hit = ngay_nghi.impact(holidays)
    today = timezone.localdate()
    items = []
    for h in holidays:
        st = ngay_nghi.state(h, today)
        items.append({**ngay_nghi.holiday_dict(h), **hit.get(h.pk, {'lesson_count': 0, 'group_count': 0}),
                      'state': st[0], 'state_label': st[1]})
    # Sắp tới / đang nghỉ trước (gần nhất trước), rồi đã qua (mới nhất trước)
    nxt = [x for x in items if x['state'] != 'past']
    past = [x for x in items if x['state'] == 'past']
    nxt.sort(key=lambda x: x['start_date'])
    past.sort(key=lambda x: x['start_date'], reverse=True)
    return Response({'items': nxt + past, 'max_days': ngay_nghi.MAX_DAYS, 'goi_y_ten': ngay_nghi.GOI_Y_TEN})


@api_view(['PATCH', 'DELETE'])
@permission_classes([CanBoTrungTam])
def ngay_nghi_detail(request, holiday_id):
    with transaction.atomic():
        h = Holiday.objects.select_for_update().filter(pk=holiday_id).first()
        if not h:
            return _loi('Ngày nghỉ không còn trong danh sách. Tải lại trang để xem bản mới nhất.', 404)
        version = str(request.data.get('version') or request.query_params.get('version') or '').replace(' ', '+')
        if version and version != h.updated_at.isoformat():
            return _loi('Ngày nghỉ này vừa được người khác sửa. Tải lại trang để xem bản mới nhất.', 409)
        if request.method == 'DELETE':
            name = h.name
            h.delete()
            return Response({'message': f'Đã xóa ngày nghỉ {name}. Các buổi học trong thời gian này hiển thị lại trên lịch.'})
        try:
            name, start, end, note = ngay_nghi.clean(request.data, instance=h)
        except ValueError as exc:
            return _loi(exc)
        h.name, h.start_date, h.end_date, h.note = name, start, end, note
        h.save()
    return Response({'message': f'Đã cập nhật ngày nghỉ {h.name}.', **ngay_nghi.holiday_dict(h)})


# ====================================================================== V17: ĐỀ XUẤT CỦA SINH VIÊN
@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def de_xuat_list(request, campaign_id):
    c = _dot(campaign_id)
    data = de_xuat.staff_list(c, request.query_params.get('status') or StudentRequest.Status.PENDING)
    return Response({'campaign': logic.campaign_dict(c), 'is_open': campaign_is_open(c),
                     'pending_count': de_xuat.pending_count(c), **data})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def de_xuat_decide(request, campaign_id, request_id):
    c = _dot(campaign_id)
    try:
        item, msg = de_xuat.decide(c, request_id, request.data.get('action'), request.data.get('decision_note'),
                                   _ten(request) or str(request.data.get('nguoi_duyet') or ''))
    except de_xuat.DeXuatError as exc:
        return _loi(exc)
    return Response({'message': msg, **de_xuat.request_dict(item)})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sv_de_xuat(request, ma_sv, campaign_id):
    c = _dot(campaign_id)
    st = _dot_cua_sv(c, ma_sv)
    if not st:
        return _loi('Bạn không có trong danh sách sinh viên đã đóng tiền của đợt này.', 403)
    try:
        if request.data.get('action') == 'withdraw':
            de_xuat.withdraw(c, st, request.data.get('request_id'))
            return Response({'message': 'Đã rút đề xuất.'})
        de_xuat.submit(c, st, request.data.get('kind'), request.data.get('reason'))
    except de_xuat.DeXuatError as exc:
        return _loi(exc)
    return Response({'message': 'Đã gửi đề xuất. Nhóm hiện tại được giữ nguyên đến khi Trung tâm duyệt.'}, status=201)


# ====================================================================== CÁC LỚP ĐANG MỞ (trang sinh viên)
@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def sv_lop_dang_mo(request, ma_sv):
    """Tổng quan cho sinh viên: lớp bồi dưỡng CĐR đang nhận đăng ký và các nhóm của đợt đang mở.
    Chỉ thông tin công khai (mã nhóm, lịch, phòng, số chỗ); không có danh sách sinh viên của người khác."""
    from .models import CauHinhLopBoiDuong, DangKyBoiDuong
    bd = []
    for ch in CauHinhLopBoiDuong.objects.order_by('loai'):
        mine = DangKyBoiDuong.objects.filter(loai=ch.loai, ma_sv=ma_sv,
                                             trang_thai__in=DangKyBoiDuong.CON_HIEU_LUC).first()
        bd.append({'loai': ch.loai, 'loai_label': ch.get_loai_display(), 'mo_dang_ky': ch.mo_dang_ky,
                   'ten_mon': ch.ten_mon, 'hoc_phi': ch.hoc_phi, 'hinh_thuc': ch.hinh_thuc,
                   'da_dang_ky': bool(mine), 'trang_thai': mine.get_trang_thai_display() if mine else ''})
    dots = []
    for c in Campaign.objects.exclude(status=Campaign.Status.DRAFT).order_by('-id')[:30]:
        c = sync_campaign_status(c)
        if c.status not in (Campaign.Status.OPEN, Campaign.Status.SCHEDULED) or c.phan_lop_xong:
            continue
        st = _dot_cua_sv(c, ma_sv)
        _, group_dicts = logic.campaign_groups(c, only_active=True)
        nhom = [{k: g.get(k) for k in ('id', 'group_code', 'subject_name', 'learning_mode', 'learning_mode_label',
                                        'capacity', 'registered', 'remaining', 'is_full', 'schedules', 'study_start',
                                        'study_end', 'lesson_total', 'lesson_off', 'lesson_actual', 'days_off')}
                for g in group_dicts]
        dots.append({'campaign': logic.campaign_dict(c), 'is_open': campaign_is_open(c), 'co_ten': bool(st),
                     'learning_mode': st.learning_mode if st else '', 'groups': nhom})
    today = timezone.localdate()
    sap_nghi = [ngay_nghi.holiday_dict(h) for h in
                Holiday.objects.filter(end_date__gte=today).order_by('start_date')[:5]]
    return Response({'boi_duong': bd, 'dots': dots, 'ngay_nghi': sap_nghi})
