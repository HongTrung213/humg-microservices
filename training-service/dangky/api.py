"""API đăng ký lớp TĐNN theo đợt.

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

from . import export, logic
from .excel_import import parse_students, parse_timetable
from .models import Campaign, CampaignStudent, ClassGroup, ClassSchedule, Registration
from .services import (RegistrationError, campaign_is_open, group_snapshot, register_or_change,
                       sync_campaign_status, sync_student_roster, sync_timetable_rows, toggle_campaign)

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
        return Response({'id': c.id, 'message': f"Bước 1 hoàn tất: đã tạo đợt với {stats['group_total']} nhóm, "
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
    students = []
    for st in c.students.select_related('registration__group').order_by('student_code'):
        try:
            reg = st.registration
        except Registration.DoesNotExist:
            reg = None
        students.append(logic.student_dict(st, reg.group.group_code if reg else None, reg.group_id if reg else None))
    return Response({'campaign': logic.campaign_dict(c), 'editable': logic.is_editable(c),
                     'is_open': campaign_is_open(c), 'stats': logic.campaign_stats(c, group_dicts),
                     'groups': group_dicts, 'students': students,
                     'week': logic.build_week(groups, request.query_params.get('tuan'))})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def import_sinh_vien(request, campaign_id):
    """Bước 2 / import lại DanhsachTATC: sinh viên đã đóng tiền + Nhóm ban đầu."""
    c = _dot(campaign_id)
    if c.status == Campaign.Status.OPEN:
        return _loi('Đóng đăng ký trước khi import lại danh sách sinh viên.')
    try:
        rows = parse_students(_file(request))
        with transaction.atomic():
            s = sync_student_roster(c, rows)
    except Exception as exc:
        return _loi(f'Không import được danh sách sinh viên: {exc}')
    msg = (f"Đã đồng bộ {s['rows']} sinh viên: {s['created']} mới, {s['updated']} cập nhật, "
           f"{s['assigned']} được gán nhóm.")
    if s['retained']:
        msg += f" Giữ {s['retained']} SV không còn trong file vì đang có nguyện vọng."
    return Response({'message': msg, 'stats': s})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def import_tkb(request, campaign_id):
    c = _dot(campaign_id)
    if c.status == Campaign.Status.OPEN:
        return _loi('Đóng đăng ký trước khi import lại TKB.')
    try:
        parsed = parse_timetable(_file(request))
        with transaction.atomic():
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
    return Response({'message': msg, 'status': c.status})


@api_view(['PATCH', 'DELETE'])
@permission_classes([CanBoTrungTam])
def sinh_vien_detail(request, campaign_id, student_id):
    c = get_object_or_404(Campaign, pk=campaign_id)
    st = get_object_or_404(CampaignStudent, pk=student_id, campaign=c)
    if request.method == 'DELETE':
        code = st.student_code
        had = Registration.objects.filter(student=st).exists()
        st.delete()
        return Response({'message': f'Đã xoá sinh viên {code}.' + (' Nguyện vọng của sinh viên cũng đã được xoá.' if had else '')})
    d = request.data
    code = (d.get('student_code') or st.student_code).strip()
    if code != st.student_code and CampaignStudent.objects.filter(campaign=c, student_code=code).exists():
        return _loi(f'MSSV {code} đã có trong đợt.')
    try:
        dob = logic.parse_date(d.get('date_of_birth')) if d.get('date_of_birth') else st.date_of_birth
    except ValueError as exc:
        return _loi(exc)
    st.student_code, st.date_of_birth = code, dob
    for f in ('full_name', 'gender', 'administrative_class', 'hl', 'note'):
        if f in d:
            setattr(st, f, (d.get(f) or '').strip())
    if not st.full_name:
        return _loi('Họ tên không được để trống.')
    st.save()
    return Response({'message': f'Đã cập nhật sinh viên {st.student_code}.'})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def doi_nhom(request, campaign_id, student_id):
    """Cán bộ đổi lớp hộ sinh viên – chỉ trong thời gian đợt đang mở (như sinh viên tự đổi)."""
    c = _dot(campaign_id)
    st = get_object_or_404(CampaignStudent, pk=student_id, campaign=c)
    if not campaign_is_open(c):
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
    if not 2 <= day <= 7:
        raise ValueError('Thứ phải từ 2 đến 7.')
    if not (1 <= sp <= 12 and 1 <= n <= 12) or sp + n - 1 > 12:
        raise ValueError('Buổi học phải nằm trong tiết 1–12.')
    sd, ed = logic.parse_date(d.get('start_date')), logic.parse_date(d.get('end_date'))
    if not sd or not ed:
        raise ValueError('Cần nhập Từ ngày và Đến ngày.')
    if ed < sd:
        raise ValueError('Ngày kết thúc phải từ ngày bắt đầu trở đi.')
    return {'day_of_week': day, 'start_period': sp, 'number_of_periods': n, 'room': (d.get('room') or '').strip()[:100],
            'start_date': sd, 'end_date': ed}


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
    return _xlsx(export.export_campaign(c), f'DanhSachDangKy_{c.id}.xlsx')


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def xuat_nhom(request, campaign_id, group_id):
    c = get_object_or_404(Campaign, pk=campaign_id)
    g = get_object_or_404(ClassGroup.objects.prefetch_related('registrations__student'), pk=group_id, campaign=c)
    return _xlsx(export.export_group(c, g), f'Danhsach_{c.id}_Nhom_{g.group_code}.xlsx')


@api_view(['GET'])
@permission_classes([CanBoTrungTam])
def si_so(request, campaign_id):
    """Sĩ số hiện tại của các nhóm – trang quản trị và trang sinh viên hỏi lại vài giây một lần."""
    c = get_object_or_404(Campaign, pk=campaign_id)
    groups = c.groups.annotate(n=Count('registrations')).order_by('group_code')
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
    reg = Registration.objects.filter(student=st).select_related('group').first()
    mine = [g for g in groups if reg and g.id == reg.group_id]      # lịch tuần: chỉ nhóm của mình
    return Response({'campaign': logic.campaign_dict(c), 'is_open': campaign_is_open(c),
                     'student': logic.student_dict(st, reg.group.group_code if reg else None, reg.group_id if reg else None),
                     'groups': group_dicts, 'week': logic.build_week(mine, request.query_params.get('tuan'))})


@api_view(['POST'])
@permission_classes([CanBoTrungTam])
def sv_chon_nhom(request, ma_sv, campaign_id):
    c = _dot(campaign_id)
    st = _dot_cua_sv(c, ma_sv)
    if not st:
        return _loi('Bạn không có trong danh sách sinh viên đã đóng tiền của đợt này.', 403)
    if not campaign_is_open(c):
        return _loi('Đợt đăng ký đã đóng, bạn không thể thay đổi nguyện vọng.')
    try:
        reg, kq = register_or_change(st, int(request.data.get('group_id') or 0), source='STUDENT', changed_by=ma_sv)
    except (ValueError, RegistrationError) as exc:
        return _loi(exc)
    new = reg.group.group_code
    msg = {'same': f'Bạn đang ở Nhóm {new}.',
           'moved': f"Đã đổi nguyện vọng từ Nhóm {kq['old']} sang Nhóm {new}.",
           'created': f'Đã đăng ký Nhóm {new}.'}[kq['action']]
    return Response({'message': msg, 'group_code': new, 'action': kq['action']})
