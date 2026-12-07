"""Nghiệp vụ đăng ký lớp TĐNN (ghép từ class-registration-standalone v11, bỏ phần WebSocket)."""
from django.db import transaction
from django.utils import timezone

from .models import Campaign, CampaignStudent, ClassGroup, ClassSchedule, Registration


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


def toggle_campaign(campaign):
    """Mở / đóng đợt. Trả về thông báo; lỗi nghiệp vụ -> RegistrationError."""
    campaign = sync_campaign_status(campaign)
    if campaign.status in (Campaign.Status.OPEN, Campaign.Status.SCHEDULED):
        campaign.status = Campaign.Status.CLOSED
        campaign.save(update_fields=['status', 'updated_at'])
        return 'Đã đóng đăng ký.'
    if not campaign.students.exists() or not campaign.groups.exists():
        raise RegistrationError('Cần hoàn tất TKB và danh sách sinh viên trước khi mở đăng ký.')
    unassigned = campaign.students.filter(registration__isnull=True).count()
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
        'group_id': group.id, 'group_code': group.group_code, 'registered': count, 'capacity': planned,
        'remaining': max(planned - count, 0), 'over': max(count - planned, 0), 'over_plan': count > planned,
    }


@transaction.atomic
def register_or_change(student, target_group_id, source='STUDENT', changed_by=''):
    """Một sinh viên chỉ thuộc một nhóm trong một đợt.

    Sĩ số (cột Số SV) là KẾ HOẠCH, không phải giới hạn cứng: vẫn đổi được sang nhóm đã đủ, giao diện báo
    "Vượt kế hoạch". Khoá dòng sinh viên + nhóm để hai thao tác đồng thời không tạo hai đăng ký.
    """
    student = CampaignStudent.objects.select_for_update().get(pk=student.pk)
    current = Registration.objects.select_for_update().filter(student=student).select_related('group').first()
    target = ClassGroup.objects.select_for_update().filter(
        pk=target_group_id, campaign_id=student.campaign_id, active=True).first()
    if not target:
        raise RegistrationError('Nhóm không tồn tại hoặc không thuộc đợt đăng ký.')
    if current and current.group_id == target.id:
        return current, {'action': 'same', 'old': target.group_code}
    if current:
        old_code = current.group.group_code
        current.group = target
        current.source = source
        current.changed_by = changed_by
        current.save(update_fields=['group', 'source', 'changed_by', 'updated_at'])
        return current, {'action': 'moved', 'old': old_code}
    reg = Registration.objects.create(student=student, group=target, source=source, changed_by=changed_by)
    return reg, {'action': 'created', 'old': None}


# ------------------------------------------------------------------ đồng bộ TKB / danh sách
def sync_timetable_rows(campaign, parsed):
    """Import lại TKB không xoá trắng Nhóm: cập nhật theo group_code, giữ nguyên Registration.
    Chặn nếu TKB mới bỏ mất nhóm đang có sinh viên."""
    parsed_by_code = {item['group_code']: item for item in parsed}
    existing = {g.group_code: g for g in ClassGroup.objects.select_for_update().filter(campaign=campaign).order_by('id')}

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
                campaign=campaign, group_code=code, subject_code=item.get('subject_code', ''),
                subject_name=item.get('subject_name', ''), capacity=item['capacity'], active=True)
            created += 1
        else:
            old = group.capacity
            group.subject_code = item.get('subject_code', '')
            group.subject_name = item.get('subject_name', '')
            group.capacity = item['capacity']
            group.active = True
            group.save(update_fields=['subject_code', 'subject_name', 'capacity', 'active'])
            updated += 1
            capacity_changed += int(old != group.capacity)
        group.schedules.all().delete()
        ClassSchedule.objects.bulk_create([ClassSchedule(group=group, **s) for s in item['schedules']])

    for code, group in existing.items():
        if code not in parsed_by_code:
            group.delete()
            deleted += 1
    return {'group_total': len(parsed_by_code), 'total_capacity': sum(int(i['capacity']) for i in parsed),
            'created': created, 'updated': updated, 'deleted': deleted, 'capacity_changed': capacity_changed}


def sync_student_roster(campaign, rows):
    """Lần đầu: Nhóm trong file DanhsachTATC -> Registration ban đầu.
    Import lại: cập nhật hồ sơ, KHÔNG đặt lại nhóm của sinh viên đã có Registration (có thể đã đổi nguyện vọng);
    sinh viên mới được gán theo Nhóm trong file. Sinh viên không còn trong file: xoá nếu chưa có Registration."""
    groups = {g.group_code: g for g in ClassGroup.objects.select_for_update().filter(campaign=campaign, active=True)}
    if not groups:
        raise ValueError('Chưa có TKB / Nhóm. Hãy tải TKB trước.')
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

    list(campaign.students.select_for_update())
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
            'removed': removed, 'retained': retained}
