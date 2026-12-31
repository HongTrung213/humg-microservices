"""Dựng dữ liệu hiển thị: tóm tắt lịch của Nhóm, lịch tuần dạng khối (calendar), chuyển sang JSON cho Gateway."""
from datetime import date, datetime, timedelta

from django.db.models import Count
from django.utils import timezone

from .models import Campaign, Registration
from .modes import LearningMode

TEN_HINH_THUC = dict(LearningMode.choices)


def _iso(v):
    return v.isoformat() if v else None


def group_summary(group, schedules):
    """Khoảng học tổng của nhóm + trạng thái Đang học / Sắp học / Đã kết thúc."""
    today = timezone.localdate()
    starts = [s.start_date for s in schedules if s.start_date]
    ends = [s.end_date for s in schedules if s.end_date]
    study_start, study_end = (min(starts) if starts else None), (max(ends) if ends else None)
    if not schedules:
        status, label = 'unknown', 'Chưa có lịch'
    elif study_end and today > study_end:
        status, label = 'ended', 'Đã kết thúc'
    elif study_start and today < study_start:
        status, label = 'upcoming', 'Sắp học'
    else:
        status, label = 'active', 'Đang học'
    return {'study_start': _iso(study_start), 'study_end': _iso(study_end), 'session_count': len(schedules),
            'study_status': status, 'study_status_label': label}


def schedule_dict(s):
    return {'id': s.id, 'day_of_week': s.day_of_week, 'day_label': s.day_label, 'start_period': s.start_period,
            'number_of_periods': s.number_of_periods, 'end_period': s.end_period, 'room': s.room,
            'time_label': s.time_label, 'start_date': _iso(s.start_date), 'end_date': _iso(s.end_date)}


def student_dict(st, group_code=None, group_id=None):
    return {'id': st.id, 'student_code': st.student_code, 'full_name': st.full_name,
            'date_of_birth': _iso(st.date_of_birth), 'gender': st.gender,
            'administrative_class': st.administrative_class, 'hl': st.hl, 'note': st.note,
            'learning_mode': st.learning_mode, 'learning_mode_label': TEN_HINH_THUC.get(st.learning_mode, ''),
            'phone': st.phone, 'cohort': st.cohort, 'tuition': st.tuition, 'deferral': st.deferral,
            'dang_ky_id': st.dang_ky_id, 'group_id': group_id, 'group_code': group_code}


def group_dict(group, registered, with_students=False):
    schedules = list(group.schedules.all())
    mode_based = group.campaign.mode_based
    d = {'id': group.id, 'group_code': group.group_code, 'subject_code': group.subject_code,
         'subject_name': group.subject_name, 'capacity': group.capacity, 'active': group.active,
         'learning_mode': group.learning_mode, 'learning_mode_label': TEN_HINH_THUC.get(group.learning_mode, ''),
         'is_full': mode_based and registered >= group.capacity,
         'time_labels': sorted({s.time_label for s in schedules if s.time_label}),
         'registered': registered, 'remaining': max(group.capacity - registered, 0),
         'over_plan_count': max(registered - group.capacity, 0), 'is_over_plan': registered > group.capacity,
         'is_at_plan': registered == group.capacity,
         'percent': min(100, round(registered * 100 / group.capacity)) if group.capacity else 0,
         'schedules': [schedule_dict(s) for s in schedules], **group_summary(group, schedules)}
    if with_students:
        regs = sorted(group.registrations.all(), key=lambda r: (r.student.full_name, r.student.student_code))
        d['students'] = [student_dict(r.student, group.group_code, group.id) for r in regs]
    return d


def campaign_dict(c):
    return {'id': c.id, 'name': c.name, 'semester': c.semester, 'academic_year': c.academic_year,
            'start_at': _iso(c.start_at), 'end_at': _iso(c.end_at), 'status': c.status,
            'mode_based': c.mode_based, 'loai': c.loai, 'loai_label': c.get_loai_display() if c.loai else '',
            'phan_lop_xong': c.phan_lop_xong,
            'status_label': c.get_status_display(), 'created_at': _iso(c.created_at), 'updated_at': _iso(c.updated_at)}


def campaign_groups(campaign, with_students=False, only_active=False):
    qs = campaign.groups.all()
    if only_active:
        qs = qs.filter(active=True)
    qs = (qs.select_related('campaign').prefetch_related('schedules')
          .annotate(registered_n=Count('registrations')).order_by('learning_mode', 'group_code'))
    if with_students:
        qs = qs.prefetch_related('registrations__student')
    groups = list(qs)
    from .ngay_nghi import lesson_summary
    tom_tat = lesson_summary(groups)      # V16: số buổi theo lịch / nghỉ / học thực tế
    return groups, [{**group_dict(g, g.registered_n, with_students), **tom_tat.get(g.pk, {})} for g in groups]


# ------------------------------------------------------------------ lịch tuần
def _week_has_events(groups, week_start):
    for g in groups:
        for s in g.schedules.all():
            d = week_start + timedelta(days=max(min(s.day_of_week - 2, 6), 0))  # 8 (CN) -> +6
            if (s.start_date and d < s.start_date) or (s.end_date and d > s.end_date):
                continue
            return True
    return False


def _assign_lanes(day_events):
    """Hai lịch chồng giờ (vd tiết 1-3 và 2-4) được đặt cạnh nhau thay vì đè lên nhau."""
    ordered = sorted(day_events, key=lambda e: (e['start_period'], e['end_period'], e['group_code']))
    clusters, current, cluster_end = [], [], 0
    for e in ordered:
        if current and e['start_period'] > cluster_end:
            clusters.append(current)
            current, cluster_end = [], 0
        current.append(e)
        cluster_end = max(cluster_end, e['end_period'])
    if current:
        clusters.append(current)
    for cluster in clusters:
        lane_ends = []
        for e in cluster:
            lane = next((i for i, end in enumerate(lane_ends) if end < e['start_period']), None)
            if lane is None:
                lane = len(lane_ends)
                lane_ends.append(e['end_period'])
            else:
                lane_ends[lane] = e['end_period']
            e['lane'] = lane
        for e in cluster:
            e['lane_count'] = max(len(lane_ends), 1)
            e['row_offset'] = e['start_period'] - 1
            e['row_span'] = e['end_period'] - e['start_period'] + 1
    return ordered


def build_week(groups, requested_week=None, registered_map=None):
    """Mỗi buổi học hiện MỘT khối liền theo đúng khoảng tiết; chỉ hiện khi ngày cụ thể nằm trong Từ ngày–Đến ngày.
    Không chỉ định tuần: tuần hiện tại, hoặc tuần có buổi học gần nhất sắp tới."""
    registered_map = registered_map or {}
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    if requested_week:
        try:
            req = datetime.strptime(requested_week, '%Y-%m-%d').date()
            week_start = req - timedelta(days=req.weekday())
        except ValueError:
            pass
    elif groups and not _week_has_events(groups, week_start):
        future = sorted(s.start_date for g in groups for s in g.schedules.all() if s.start_date and s.start_date >= today)
        if future:
            week_start = future[0] - timedelta(days=future[0].weekday())

    by_day = {d: [] for d in range(2, 9)}
    for g in groups:
        for s in g.schedules.all():
            if s.day_of_week < 2 or s.day_of_week > 8:
                continue
            d = week_start + timedelta(days=s.day_of_week - 2)
            if (s.start_date and d < s.start_date) or (s.end_date and d > s.end_date):
                continue
            sp = max(int(s.start_period or 1), 1)
            if sp > 13:
                continue
            ep = min(sp + max(int(s.number_of_periods or 1), 1) - 1, 13)
            by_day[s.day_of_week].append({
                'group_id': g.id, 'group_code': g.group_code, 'room': s.room, 'date': d.isoformat(),
                'time_label': s.time_label, 'learning_mode': g.learning_mode,
                'start_period': sp, 'end_period': ep, 'start_date': _iso(s.start_date), 'end_date': _iso(s.end_date),
                'registered': registered_map.get(g.id, getattr(g, 'registered_n', 0)), 'capacity': g.capacity})
    co_cn = bool(by_day[8])
    from .ngay_nghi import mark_week
    nghi = mark_week(by_day, week_start)      # V16: buổi trùng ngày nghỉ bị ẩn, lịch gốc giữ nguyên
    days = []
    for d in range(2, 9):
        if d == 8 and not co_cn:
            continue          # chỉ hiện cột Chủ nhật khi tuần có buổi học Chủ nhật
        dd = week_start + timedelta(days=d - 2)
        hols, cancelled = nghi.get(d, ([], 0))
        days.append({'day_of_week': d, 'label': 'Chủ nhật' if d == 8 else f'Thứ {d}', 'date': dd.isoformat(),
                     'events': _assign_lanes(by_day[d]), 'holidays': hols, 'cancelled': cancelled})
    return {'week_start': week_start.isoformat(), 'week_end': (week_start + timedelta(days=6)).isoformat(),
            'week_cancelled': sum(day['cancelled'] for day in days),
            'prev_week': (week_start - timedelta(days=7)).isoformat(),
            'next_week': (week_start + timedelta(days=7)).isoformat(),
            'calendar_days': days, 'period_labels': list(range(1, 14)),
            'week_has_events': any(day['events'] for day in days)}


def campaign_stats(campaign, group_dicts):
    student_total = campaign.students.count()
    registered_total = Registration.objects.filter(student__campaign=campaign).count()
    total_capacity = sum(g['capacity'] for g in group_dicts)
    return {'student_total': student_total, 'registered_total': registered_total,
            'unregistered_total': max(student_total - registered_total, 0), 'total_capacity': total_capacity,
            'capacity_warning': max(student_total - total_capacity, 0), 'group_total': len(group_dicts),
            'percent': round(registered_total * 100 / student_total) if student_total else 0}


def is_editable(campaign):
    return campaign.status != Campaign.Status.OPEN


def parse_date(v):
    if not v:
        return None
    if isinstance(v, date):
        return v
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(str(v).strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f'Ngày không hợp lệ: {v}')
