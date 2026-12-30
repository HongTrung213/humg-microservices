"""Nghiệp vụ đăng ký lớp theo đợt (ghép từ ứng dụng TATC 2027 V15, bỏ phần WebSocket – trang hỏi lại sĩ số).

Thứ tự khoá dòng giống V15: đợt -> sinh viên -> đăng ký hiện tại -> nhóm, để hai thao tác đồng thời
(sinh viên chọn nhóm, cán bộ xếp nhóm, nhập file) không tạo hai đăng ký hay vượt sĩ số.
"""
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from .models import Campaign, CampaignStudent, ClassGroup, ClassSchedule, Registration
from .modes import LearningMode
from .roster import sync_flat


class RegistrationError(Exception):
    pass


# ------------------------------------------------------------------ trạng thái đợt
def sync_campaign_status(campaign):
    """SCHEDULED tự chuyển OPEN khi tới giờ mở; OPEN / SCHEDULED tự CLOSED khi quá giờ đóng."""
    now = timezone.now()
    new_status = campaign.status
    if campaign.status == Campaign.Status.SCHEDULED and (not campaign.start_at or now >= campaign.start_at):
        new_status = Campaign.Status.OPEN
    if campaign.status in (Campaign.Status.SCHEDULED, Campaign.Status.OPEN) and campaign.end_at and now >= campaign.end_at:
        new_status = Campaign.Status.CLOSED
    if new_status != campaign.status:
        campaign.status = new_status
        campaign.save(update_fields=['status', 'updated_at'])
    return campaign


def campaign_is_open(campaign):
    campaign = sync_campaign_status(campaign)
    now = timezone.now()
    if campaign.status != Campaign.Status.OPEN:
        return False
    if campaign.start_at and now < campaign.start_at:
        return False
    if campaign.end_at and now >= campaign.end_at:
        return False
    return True


def lock_import(campaign):
    """Nhập file chỉ khi đợt đã đóng và không có lịch mở."""
    current = Campaign.objects.select_for_update().get(pk=campaign.pk)
    if current.status in (Campaign.Status.OPEN, Campaign.Status.SCHEDULED):
        raise ValueError('Đóng đợt và hủy lịch mở trước khi nhập file.')
    return current


@transaction.atomic
def toggle_campaign(campaign):
    """Mở / đóng đợt. Trả về thông báo; lỗi nghiệp vụ -> RegistrationError."""
    campaign = sync_campaign_status(Campaign.objects.select_for_update().get(pk=campaign.pk))
    if campaign.status in (Campaign.Status.OPEN, Campaign.Status.SCHEDULED):
        campaign.status = Campaign.Status.CLOSED
        campaign.save(update_fields=['status', 'updated_at'])
        return 'Đã đóng đăng ký.'
    if campaign.phan_lop_xong:
        raise RegistrationError('Đợt đã kết thúc phân lớp, không mở lại được.')
    if not campaign.students.exists() or not campaign.groups.exists():
        raise RegistrationError('Cần hoàn tất TKB và danh sách sinh viên trước khi mở đăng ký.')
    if campaign.mode_based:
        active = campaign.groups.filter(active=True)
        if (not active.exists() or active.filter(schedules__isnull=True).exists()
                or campaign.students.exclude(learning_mode__in=active.values('learning_mode')).exists()
                or campaign.students.filter(learning_mode='').exists()):
            raise RegistrationError('Kiểm tra lịch và nhóm đang hoạt động cho từng hình thức học: '
                                    'mỗi hình thức có sinh viên cần ít nhất một nhóm hoạt động, nhóm hoạt động phải có lịch.')
    else:
        from .de_xuat import deferred_ids
        unassigned = campaign.students.filter(registration__isnull=True).exclude(pk__in=list(deferred_ids(campaign))).count()
        if unassigned:
            raise RegistrationError(f'Còn {unassigned} sinh viên chưa được xếp vào Nhóm. Hãy xử lý trước khi mở đăng ký.')
    now = timezone.now()
    if campaign.end_at and campaign.end_at <= now:
        raise RegistrationError('Thời gian đóng đăng ký đã qua. Hãy sửa lại thời gian trước khi mở.')
    campaign.status = (Campaign.Status.SCHEDULED if campaign.start_at and campaign.start_at > now
                       else Campaign.Status.OPEN)
    campaign.save(update_fields=['status', 'updated_at'])
    return ('Đã mở đăng ký.' if campaign.status == Campaign.Status.OPEN
            else f'Đã lên lịch mở lúc {timezone.localtime(campaign.start_at):%H:%M %d/%m/%Y}.')


# ------------------------------------------------------------------ chọn / đổi nhóm
def group_snapshot(group, registered=None):
    count = group.registrations.count() if registered is None else registered
    planned = group.capacity
    return {
        'group_id': group.id, 'group_code': group.group_code, 'mode': group.learning_mode,
        'full': group.campaign.mode_based and count >= planned,
        'registered': count, 'capacity': planned,
        'remaining': max(planned - count, 0), 'over': max(count - planned, 0), 'over_plan': count > planned,
    }


@transaction.atomic
def register_or_change(student, target_group_id, source='STUDENT', changed_by=''):
    """Một sinh viên chỉ thuộc một nhóm trong một đợt.

    Đợt cũ: sĩ số là KẾ HOẠCH – vẫn đổi được sang nhóm đã đủ, giao diện báo "Vượt kế hoạch".
    Đợt phân hình thức: chỉ nhóm cùng hình thức, đang hoạt động; sĩ số là giới hạn cứng. Sinh viên chỉ chọn khi đợt
    đang mở; cán bộ (source STAFF) xếp được cả khi đợt đã đóng để xếp những người chưa chọn.
    """
    campaign = Campaign.objects.select_for_update().get(pk=student.campaign_id)
    if campaign.phan_lop_xong:
        raise RegistrationError('Đợt đã kết thúc phân lớp.')
    if campaign.mode_based and source == 'STUDENT' and not campaign_is_open(campaign):
        raise RegistrationError('Đợt chưa mở hoặc đã đóng.')
    student = CampaignStudent.objects.select_for_update().filter(pk=student.pk, campaign=campaign).first()
    if not student:
        raise RegistrationError('Hồ sơ không còn trong đợt.')
    from .de_xuat import is_deferred
    if is_deferred(student):      # V17: đã duyệt bảo lưu -> không xếp lớp trong đợt này (cán bộ hủy bảo lưu trước)
        raise RegistrationError('Sinh viên đã được duyệt bảo lưu đợt sau nên không đăng ký lớp trong đợt này.')
    current = Registration.objects.select_for_update().filter(student=student).select_related('group').first()
    targets = ClassGroup.objects.select_for_update().filter(pk=target_group_id, campaign=campaign, active=True)
    if campaign.mode_based:
        targets = targets.filter(learning_mode=student.learning_mode)
    target = targets.first()
    if not target:
        raise RegistrationError('Nhóm không thuộc đợt hoặc hình thức học của sinh viên, hoặc đang tạm khóa.'
                                if campaign.mode_based else 'Nhóm không tồn tại hoặc không thuộc đợt đăng ký.')
    if current and current.group_id == target.id:
        return current, {'action': 'same', 'old': target.group_code}
    if campaign.mode_based and target.registrations.count() >= target.capacity:
        raise RegistrationError('Lớp đã đủ sĩ số. Lựa chọn cũ được giữ nguyên.')
    if current:
        old_code = current.group.group_code
        current.group = target
        current.source = source
        current.changed_by = changed_by
        current.save(update_fields=['group', 'source', 'changed_by', 'updated_at'])
        return current, {'action': 'moved', 'old': old_code}
    reg = Registration.objects.create(student=student, group=target, source=source, changed_by=changed_by)
    return reg, {'action': 'created', 'old': None}


@transaction.atomic
def unassign(campaign, student, group_id=None):
    """Gỡ sinh viên khỏi nhóm: trả lại chỗ, giữ hồ sơ và hình thức học (V15). Cán bộ gỡ được cả khi đợt đã đóng."""
    campaign = Campaign.objects.select_for_update().get(pk=campaign.pk)
    if campaign.phan_lop_xong:
        raise RegistrationError('Đợt đã kết thúc phân lớp.')
    student = CampaignStudent.objects.select_for_update().get(pk=student.pk, campaign=campaign)
    current = Registration.objects.select_for_update().filter(student=student).select_related('group').first()
    if not current:
        raise RegistrationError('Sinh viên hiện chưa đăng ký nhóm nào.')
    if group_id is not None and str(current.group_id) != str(group_id):
        raise RegistrationError('Thông tin đăng ký đã thay đổi. Hãy tải lại trang rồi kiểm tra trước khi gỡ.')
    code = current.group.group_code
    current.delete()
    return code


# ------------------------------------------------------------------ đồng bộ TKB / danh sách
@transaction.atomic
def sync_timetable_rows(campaign, parsed):
    """Nhập lại TKB không xoá trắng Nhóm: cập nhật theo mã nhóm, giữ nguyên đăng ký và trạng thái cán bộ đã chọn.
    TKB có cột / khối hình thức học thì đợt là đợt phân hình thức. Chặn nếu TKB mới bỏ mất nhóm đang có sinh viên."""
    current = lock_import(campaign)
    by_mode = bool(parsed[0].get('learning_mode'))
    if by_mode != current.mode_based:
        if current.groups.exists() or current.students.exists():
            raise ValueError('TKB khác loại đợt hiện tại (có / không phân hình thức học). Hãy tạo đợt mới.')
        current.mode_based = campaign.mode_based = by_mode
        current.save(update_fields=['mode_based', 'updated_at'])
    parsed_by_code = {item['group_code']: item for item in parsed}
    existing = {g.group_code: g for g in ClassGroup.objects.select_for_update().filter(campaign=current).order_by('id')}

    missing_registered = []
    for code, group in existing.items():
        if code not in parsed_by_code:
            count = Registration.objects.filter(group=group).count()
            if count:
                missing_registered.append(f'Nhóm {code} ({count} SV)')
    if missing_registered:
        raise ValueError('TKB mới không còn các nhóm đang có sinh viên: ' + ', '.join(missing_registered))

    created = updated = deleted = capacity_changed = 0
    for code, item in parsed_by_code.items():
        group = existing.get(code)
        if group is None:
            group = ClassGroup.objects.create(
                campaign=current, group_code=code, subject_code=item.get('subject_code', ''),
                subject_name=item.get('subject_name', ''), capacity=item['capacity'],
                active=item.get('active', True), learning_mode=item.get('learning_mode', ''))
            created += 1
        else:
            old = group.capacity
            group.subject_code = item.get('subject_code', '')
            group.subject_name = item.get('subject_name', '')
            group.capacity = item['capacity']
            if by_mode and (group.registrations.count() > group.capacity or
                            (group.learning_mode != item['learning_mode'] and group.registrations.exists())):
                raise ValueError(f'Nhóm {code} có sinh viên vượt sĩ số hoặc khác hình thức mới.')
            group.learning_mode = item.get('learning_mode', '')
            if not by_mode:
                group.active = True
            # Đợt phân hình thức: giữ trạng thái Hoạt động / Dự phòng cán bộ đã chọn.
            group.save(update_fields=['subject_code', 'subject_name', 'capacity', 'learning_mode', 'active'])
            updated += 1
            capacity_changed += int(old != group.capacity)
        group.schedules.all().delete()
        ClassSchedule.objects.bulk_create([ClassSchedule(group=group, **s) for s in item['schedules']])

    for code, group in existing.items():
        if code not in parsed_by_code:
            group.delete()
            deleted += 1
    return {'group_total': len(parsed_by_code),
            'total_capacity': sum(g.capacity for g in current.groups.filter(active=True)),
            'created': created, 'updated': updated, 'deleted': deleted, 'capacity_changed': capacity_changed,
            'mode_based': current.mode_based}


@transaction.atomic
def sync_student_roster(campaign, rows):
    """Đợt phân hình thức: danh sách phẳng (MSSV, họ tên, SĐT, hình thức…) – nạp lại theo MSSV, giữ hồ sơ ngoài file.
    Đợt cũ: lần đầu Nhóm trong file DanhsachTATC -> Registration ban đầu; nạp lại cập nhật hồ sơ, KHÔNG đặt lại nhóm
    của sinh viên đã có đăng ký; sinh viên không còn trong file bị xoá nếu chưa có đăng ký."""
    campaign = lock_import(campaign)
    groups = {g.group_code: g for g in ClassGroup.objects.select_for_update().filter(campaign=campaign, active=True)}
    if not groups:
        raise ValueError('Chưa có TKB / Nhóm đang hoạt động. Hãy tải TKB trước.')
    if not rows:
        raise ValueError('Danh sách trống.')
    if campaign.mode_based:
        if not all(r.get('learning_mode') for r in rows):
            raise ValueError('Đợt này cần danh sách có hình thức học (mẫu một sheet "Danh sách" hoặc hai sheet '
                             'Học trực tiếp / Học trực tuyến).')
        return sync_flat(campaign, rows, groups)
    if any(r.get('learning_mode') for r in rows):
        raise ValueError('TKB của đợt chưa có hình thức học. Hãy tạo đợt mới bằng TKB phân hình thức.')
    unknown = sorted({r['group_code'] for r in rows if r.get('group_code') not in groups})
    if unknown:
        raise ValueError('Danh sách sinh viên có Nhóm không tồn tại trong TKB: ' + ', '.join(unknown))
    mismatches = []
    for r in rows:
        g = groups[r['group_code']]
        fs, gs = (r.get('subject_code') or '').strip(), (g.subject_code or '').strip()
        if fs and gs and fs != gs:
            mismatches.append(f"{r['student_code']}: file {fs} / TKB {gs}")
    if mismatches:
        raise ValueError('Mã môn trong danh sách không khớp TKB: ' + '; '.join(mismatches[:10]))

    incoming = {r['student_code'] for r in rows}
    created = updated = assigned = removed = retained = 0
    for r in rows:
        student, was_created = CampaignStudent.objects.update_or_create(
            campaign=campaign, student_code=r['student_code'],
            defaults={'full_name': r['full_name'], 'date_of_birth': r['date_of_birth'],
                      'gender': r.get('gender', ''), 'administrative_class': r.get('administrative_class', ''),
                      'hl': r.get('hl', ''), 'note': r.get('note', '')})
        created += int(was_created)
        updated += int(not was_created)
        if not Registration.objects.filter(student=student).exists():
            Registration.objects.create(student=student, group=groups[r['group_code']], source='IMPORT')
            assigned += 1
    for student in campaign.students.exclude(student_code__in=incoming):
        if Registration.objects.filter(student=student).exists():
            retained += 1
        else:
            student.delete()
            removed += 1
    return {'rows': len(rows), 'created': created, 'updated': updated, 'assigned': assigned,
            'removed': removed, 'retained': retained, 'warnings': []}


def mode_summary(campaign):
    """Theo từng hình thức: số nhóm hoạt động, sinh viên, đã chọn, còn chỗ, thiếu chỗ (V15)."""
    groups = list(campaign.groups.annotate(n=Count('registrations')))
    counts = {r['learning_mode']: r for r in campaign.students.values('learning_mode').annotate(
        total=Count('pk'), missing=Count('pk', filter=Q(phone='')))}
    out = []
    for mode, label in LearningMode.choices:
        active = [g for g in groups if g.active and g.learning_mode == mode]
        total = counts.get(mode, {}).get('total', 0)
        registered = Registration.objects.filter(student__campaign=campaign, student__learning_mode=mode).count()
        capacity = sum(g.capacity for g in active)
        out.append({'mode': mode, 'label': label, 'groups': len(active), 'total': total,
                    'missing_phone': counts.get(mode, {}).get('missing', 0), 'capacity': capacity,
                    'registered': registered, 'waiting': total - registered,
                    'free': max(capacity - sum(g.n for g in active), 0), 'shortage': max(0, total - capacity)})
    return out
