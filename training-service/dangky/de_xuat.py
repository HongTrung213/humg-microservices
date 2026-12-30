"""Đề xuất của sinh viên (port V17 của phần mềm TATC): đổi hình thức học hoặc bảo lưu sang đợt sau.

Không thay đổi gì cho đến khi cán bộ Trung tâm duyệt:
- Duyệt đổi hình thức: trả chỗ ở nhóm cũ (nếu hình thức thay đổi), sinh viên chọn lại nhóm của hình thức mới.
- Duyệt bảo lưu: trả chỗ đã đăng ký; sinh viên không đăng ký lớp trong đợt này nữa, xếp cuối danh sách xuất Excel.
- Từ chối: bắt buộc ghi lý do để sinh viên biết. Hủy bảo lưu: sinh viên đăng ký lại được khi đợt còn mở.
"""
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from .models import Campaign, CampaignStudent, ClassGroup, Registration, StudentRequest
from .modes import LearningMode

Kind, Status = StudentRequest.Kind, StudentRequest.Status


class DeXuatError(Exception):
    pass


def _iso(v):
    return v.isoformat() if v else None


def approved_deferrals():
    return StudentRequest.objects.filter(kind=Kind.DEFER, status=Status.APPROVED)


def deferred_ids(campaign):
    """{student_id: lý do} của sinh viên đã được duyệt bảo lưu trong đợt."""
    return dict(approved_deferrals().filter(student__campaign=campaign).values_list('student_id', 'reason'))


def is_deferred(student):
    return approved_deferrals().filter(student=student).exists()


def approved_modes(campaign):
    """Hình thức học đã duyệt gần nhất theo MSSV – để file Excel cũ nạp lại không làm mất kết quả duyệt."""
    rows = StudentRequest.objects.filter(student__campaign=campaign, kind=Kind.MODE, status=Status.APPROVED)
    return dict(rows.order_by('decided_at', 'pk').values_list('student__student_code', 'new_mode'))


def other_mode(student):
    return {'OFFLINE': 'ONLINE', 'ONLINE': 'OFFLINE'}.get(student.learning_mode, '')


def pending_count(campaign):
    return StudentRequest.objects.filter(student__campaign=campaign, status=Status.PENDING).count()


def request_dict(r, with_student=False):
    d = {'id': r.id, 'kind': r.kind, 'kind_label': r.get_kind_display(), 'status': r.status,
         'status_label': r.get_status_display(), 'old_mode': r.old_mode, 'old_mode_label': r.get_old_mode_display(),
         'new_mode': r.new_mode, 'new_mode_label': r.get_new_mode_display(), 'reason': r.reason,
         'summary': r.summary, 'decision_note': r.decision_note, 'decided_by': r.decided_by,
         'decided_at': _iso(r.decided_at), 'created_at': _iso(r.created_at), 'updated_at': _iso(r.updated_at)}
    if with_student:
        st = r.student
        try:
            reg = st.registration
        except Registration.DoesNotExist:
            reg = None
        d['student'] = {'id': st.id, 'student_code': st.student_code, 'full_name': st.full_name, 'phone': st.phone,
                        'cohort': st.cohort, 'learning_mode': st.learning_mode,
                        'group_code': reg.group.group_code if reg else ''}
    return d


def student_state(campaign, student):
    """Phần "Đề xuất" trên trang của sinh viên: đề xuất gần nhất, đã bảo lưu chưa, hình thức còn lại có lớp không."""
    latest = student.requests.order_by('-created_at', '-pk').first()
    other = other_mode(student) if campaign.mode_based else ''
    if other and not campaign.groups.filter(active=True, learning_mode=other).exists():
        other = ''
    return {'change_request': request_dict(latest) if latest else None, 'deferred': is_deferred(student),
            'other_mode': other, 'other_mode_label': LearningMode(other).label if other else ''}


def free_by_mode(campaign):
    free = {}
    for g in campaign.groups.filter(active=True).annotate(registered=Count('registrations')):
        free[g.learning_mode] = free.get(g.learning_mode, 0) + max(g.capacity - g.registered, 0)
    return free


def staff_list(campaign, chosen):
    rows = StudentRequest.objects.filter(student__campaign=campaign)
    counts = rows.aggregate(**{s.lower(): Count('pk', filter=Q(status=s)) for s in Status.values})
    if chosen not in Status.values and chosen != 'DEFERRED':
        chosen = 'ALL' if chosen == 'ALL' else Status.PENDING
    if chosen == 'DEFERRED':        # bộ lọc "Đang bảo lưu"
        rows = rows.filter(kind=Kind.DEFER, status=Status.APPROVED)
    elif chosen != 'ALL':
        rows = rows.filter(status=chosen)
    rows = rows.select_related('student__registration__group')
    rows = rows.order_by('created_at', 'pk') if chosen == Status.PENDING else rows.order_by('-updated_at', '-pk')
    free = free_by_mode(campaign)
    items = []
    for r in rows:
        d = request_dict(r, with_student=True)
        d['free'] = free.get(r.new_mode, 0)
        items.append(d)
    filters = [{'value': s, 'label': Status(s).label, 'count': counts[s.lower()]} for s in Status.values]
    filters.insert(2, {'value': 'DEFERRED', 'label': 'Đang bảo lưu',
                       'count': approved_deferrals().filter(student__campaign=campaign).count()})
    filters.append({'value': 'ALL', 'label': 'Tất cả', 'count': sum(counts.values())})
    return {'selected': chosen, 'filters': filters, 'items': items}


@transaction.atomic
def submit(campaign, student, kind, reason):
    from .services import campaign_is_open
    campaign = Campaign.objects.select_for_update().get(pk=campaign.pk)
    student = CampaignStudent.objects.select_for_update().get(pk=student.pk)
    if not campaign_is_open(campaign):
        raise DeXuatError('Đợt đăng ký đã đóng. Hãy liên hệ Trung tâm.')
    if campaign.phan_lop_xong:
        raise DeXuatError('Đợt đã kết thúc phân lớp.')
    if student.requests.filter(status=Status.PENDING).exists():
        raise DeXuatError('Bạn đang có một đề xuất chờ duyệt. Hãy rút đề xuất đó trước khi gửi đề xuất mới.')
    if is_deferred(student):
        raise DeXuatError('Bạn đã được duyệt bảo lưu. Hãy liên hệ Trung tâm nếu muốn thay đổi.')
    if kind not in Kind.values:
        raise DeXuatError('Chọn nội dung đề xuất.')
    reason = ' '.join(str(reason or '').split())
    if len(reason) < 5:
        raise DeXuatError('Ghi rõ lý do, ít nhất 5 ký tự.')
    if len(reason) > 500:
        raise DeXuatError('Lý do tối đa 500 ký tự.')
    target = ''
    if kind == Kind.MODE:
        target = other_mode(student) if campaign.mode_based else ''
        if not target or not campaign.groups.filter(active=True, learning_mode=target).exists():
            raise DeXuatError('Đợt này chưa có lớp cho hình thức học còn lại.')
    return StudentRequest.objects.create(student=student, kind=kind, old_mode=student.learning_mode,
                                         new_mode=target, reason=reason)


@transaction.atomic
def withdraw(campaign, student, request_id):
    from .services import campaign_is_open
    campaign = Campaign.objects.select_for_update().get(pk=campaign.pk)
    if not campaign_is_open(campaign):
        raise DeXuatError('Đợt đăng ký đã đóng. Hãy liên hệ Trung tâm.')
    pending = StudentRequest.objects.select_for_update().filter(student=student, status=Status.PENDING).first()
    if not pending or str(pending.pk) != str(request_id):
        raise DeXuatError('Đề xuất này đã được xử lý.')
    pending.status, pending.decided_at = Status.WITHDRAWN, timezone.now()
    pending.save()
    return pending


@transaction.atomic
def decide(campaign, request_id, action, note, who):
    """Cán bộ duyệt / từ chối / hủy bảo lưu. Khoá đợt trước như mọi thao tác ghi đăng ký khác."""
    campaign = Campaign.objects.select_for_update().get(pk=campaign.pk)
    item = StudentRequest.objects.filter(pk=request_id, student__campaign=campaign).first()
    if not item:
        raise DeXuatError('Không tìm thấy đề xuất.')
    student = CampaignStudent.objects.select_for_update().get(pk=item.student_id)
    item = StudentRequest.objects.select_for_update().get(pk=item.pk)
    note = ' '.join(str(note or '').split())[:255]
    expected = Status.APPROVED if action == 'undo' else Status.PENDING
    if item.status != expected or (action == 'undo' and item.kind != Kind.DEFER):
        raise DeXuatError('Đề xuất này đã được xử lý hoặc sinh viên đã rút.')
    if campaign.phan_lop_xong:
        raise DeXuatError('Đợt đã kết thúc phân lớp, không thay đổi được.')
    ten = f'{student.full_name} ({student.student_code})'
    if action == 'reject':
        if not note:
            raise DeXuatError('Nhập lý do từ chối để sinh viên biết.')
        item.status = Status.REJECTED
        msg = f'Đã từ chối đề xuất của {ten}. Hồ sơ và lớp giữ nguyên.'
    elif action == 'undo':
        item.status = Status.REVOKED
        msg = f'Đã hủy bảo lưu của {ten}. Sinh viên có thể đăng ký lại khi đợt mở.'
    elif action == 'approve':
        released = ''
        if item.kind == Kind.MODE and not campaign.groups.filter(active=True, learning_mode=item.new_mode).exists():
            raise DeXuatError('Chưa có lớp hoạt động cho hình thức này.')
        if item.kind == Kind.DEFER or student.learning_mode != item.new_mode:
            current = Registration.objects.select_for_update().filter(student=student).first()
            if current:
                group = ClassGroup.objects.get(pk=current.group_id)
                current.delete()
                released = f' Đã trả lại chỗ ở Nhóm {group.group_code}.'
        if item.kind == Kind.MODE:
            student.learning_mode = item.new_mode
            student.save(update_fields=['learning_mode'])
            result = f'chuyển sang {LearningMode(item.new_mode).label}. Sinh viên đăng nhập lại để chọn nhóm mới'
        else:
            result = 'bảo lưu đợt sau'
        item.status = Status.APPROVED
        msg = f'Đã duyệt cho {ten} {result}.{released}'
    else:
        raise DeXuatError('Thao tác không phù hợp.')
    if note:
        item.decision_note = note
    item.decided_at, item.decided_by = timezone.now(), (who or '')[:150]
    item.save()
    return item, msg
