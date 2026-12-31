"""Ngày nghỉ chung của Trung tâm (port V16 của phần mềm TATC).

- Áp dụng cho mọi đợt, mọi nhóm. Lịch gốc của nhóm (ClassSchedule) KHÔNG bị sửa.
- Buổi học trùng ngày nghỉ: ẩn khỏi lịch tuần (đếm "buổi không học"), không tính vào số buổi học thực tế.
- Kỳ nghỉ dài tối đa 90 ngày để bắt lỗi gõ nhầm năm.
"""
from collections import defaultdict
from datetime import date, timedelta

from django.utils import timezone

from .models import ClassSchedule, Holiday

MAX_DAYS = 90
GOI_Y_TEN = ['Tết Dương lịch', 'Tết Nguyên đán', 'Giỗ Tổ Hùng Vương', 'Ngày Chiến thắng 30/4',
             'Quốc tế Lao động 1/5', 'Quốc khánh 2/9', 'Ngày Nhà giáo Việt Nam 20/11']


def _iso(v):
    return v.isoformat() if v else None


def class_dates(schedule, start=None, end=None):
    """Các ngày học thật của một buổi học hằng tuần (thứ 2..7, 8 = Chủ nhật), có thể giới hạn trong khoảng."""
    if not schedule.start_date or not schedule.end_date or not 2 <= schedule.day_of_week <= 8:
        return []
    first = max(schedule.start_date, start or schedule.start_date)
    last = min(schedule.end_date, end or schedule.end_date)
    if last < first:
        return []
    first += timedelta(days=(schedule.day_of_week - 2 - first.weekday()) % 7)
    return [first + timedelta(days=n) for n in range(0, (last - first).days + 1, 7)]


def days_off_between(start, end):
    """{ngày: [Holiday, ...]} cho mọi ngày nghỉ trong khoảng. Cho phép các kỳ nghỉ chồng nhau."""
    result = defaultdict(list)
    if not start or not end:
        return result
    for h in Holiday.objects.filter(start_date__lte=end, end_date__gte=start):
        d = max(h.start_date, start)
        while d <= min(h.end_date, end):
            result[d].append(h)
            d += timedelta(days=1)
    return result


def holiday_dict(h):
    return {'id': h.id, 'name': h.name, 'start_date': _iso(h.start_date), 'end_date': _iso(h.end_date),
            'note': h.note, 'days': h.days, 'version': _iso(h.updated_at), 'created_by': h.created_by}


def lesson_summary(groups):
    """{group_id: {lesson_total, lesson_off, lesson_actual, days_off: [...]}} – một truy vấn ngày nghỉ cho cả đợt."""
    dates = {g.pk: [d for s in g.schedules.all() for d in class_dates(s)] for g in groups}
    every = [d for rows in dates.values() for d in rows]
    off = days_off_between(min(every), max(every)) if every else {}
    out = {}
    for g in groups:
        rows = dates[g.pk]
        missed = [d for d in rows if d in off]
        hols = sorted({h.pk: h for d in missed for h in off[d]}.values(), key=lambda h: (h.start_date, h.end_date))
        out[g.pk] = {'lesson_total': len(rows), 'lesson_off': len(missed), 'lesson_actual': len(rows) - len(missed),
                     'days_off': [{'name': h.name, 'start_date': _iso(h.start_date), 'end_date': _iso(h.end_date),
                                   'days': h.days} for h in hols]}
    return out


def impact(holidays):
    """Số buổi học / số nhóm (đang hoạt động) bị nghỉ do từng ngày nghỉ."""
    if not holidays:
        return {}
    schedules = list(ClassSchedule.objects.filter(
        group__active=True, start_date__lte=max(h.end_date for h in holidays),
        end_date__gte=min(h.start_date for h in holidays)))
    out = {}
    for h in holidays:
        hits = [(s.group_id, len(class_dates(s, h.start_date, h.end_date))) for s in schedules]
        out[h.pk] = {'lesson_count': sum(n for _, n in hits), 'group_count': len({g for g, n in hits if n})}
    return out


def state(h, today=None):
    today = today or timezone.localdate()
    if h.end_date < today:
        return 'past', 'Đã qua'
    if h.start_date <= today:
        return 'now', 'Đang nghỉ'
    return 'next', 'Sắp tới'


def ranges(around=None):
    """Danh sách ngày nghỉ gọn cho trình sửa nhóm (tính số buổi nghỉ ngay trên trình duyệt)."""
    qs = Holiday.objects.all()
    if around:
        qs = qs.filter(end_date__gte=around - timedelta(days=400), start_date__lte=around + timedelta(days=400))
    return [{'name': h.name, 'start_date': _iso(h.start_date), 'end_date': _iso(h.end_date)} for h in qs]


def clean(data, instance=None):
    """Kiểm tra dữ liệu ngày nghỉ. Trả (name, start, end, note) hoặc ném ValueError với câu tiếng Việt."""
    from .logic import parse_date
    name = ' '.join(str(data.get('name') or '').split())[:100]
    note = ' '.join(str(data.get('note') or '').split())[:255]
    if not name:
        raise ValueError('Nhập tên ngày nghỉ.')
    start = parse_date(data.get('start_date'))
    if not start:
        raise ValueError('Chọn ngày bắt đầu nghỉ.')
    end = parse_date(data.get('end_date')) or start
    if end < start:
        raise ValueError('Ngày cuối phải từ ngày bắt đầu trở đi.')
    if (end - start).days >= MAX_DAYS:
        raise ValueError(f'Một kỳ nghỉ tối đa {MAX_DAYS} ngày. Hãy kiểm tra lại năm.')
    dup = Holiday.objects.filter(name=name, start_date=start, end_date=end)
    if instance is not None:
        dup = dup.exclude(pk=instance.pk)
    if dup.exists():
        raise ValueError('Ngày nghỉ này đã có trong danh sách.')
    return name, start, end, note


def mark_week(by_day, week_start):
    """Đánh dấu ngày nghỉ trong tuần: bỏ buổi trùng ngày nghỉ, trả {day_of_week: (holidays, cancelled)}."""
    off = days_off_between(week_start, week_start + timedelta(days=6))
    marks = {}
    for dow, events in by_day.items():
        d = week_start + timedelta(days=dow - 2)
        if d in off:
            marks[dow] = ([{'name': h.name, 'start_date': _iso(h.start_date), 'end_date': _iso(h.end_date)}
                           for h in off[d]], len(events))
            events.clear()
    return marks


def is_day_off(d):
    return isinstance(d, date) and Holiday.objects.filter(start_date__lte=d, end_date__gte=d).exists()
