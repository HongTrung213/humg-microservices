"""Sửa nhóm và lịch khi đang mở đăng ký (V15): thêm, sửa, sao chép, xoá nhóm; thêm / sửa / xoá buổi học.

Luật giữ nguyên V15:
- Mã nhóm duy nhất trong đợt (1 và 01 là cùng mã); đổi mã giữ nguyên sinh viên.
- Nhóm hoạt động cần ít nhất một buổi; nhóm dự phòng có thể chưa có lịch.
- Không đổi hình thức, chuyển sang dự phòng, xoá nhóm có sinh viên, hay giảm sĩ số xuống dưới số đã đăng ký.
- Đổi lịch của nhóm đã có sinh viên cần xác nhận. Hai cán bộ cùng sửa: bản cũ bị từ chối (so phiên bản).
- Kiểm tra trùng tiết theo thứ, tiết và ngày thực tế trong cùng nhóm; không kiểm tra trùng phòng giữa các nhóm.
"""
import hashlib
import json
import re

from django import forms
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction

from .excel_import import _group_code
from .models import Campaign, ClassSchedule
from .modes import LearningMode


CLOCK_RANGE = re.compile(r'\s*(\d{1,2})\s*[hg:.]\s*(\d{2})?\s*[-–—]\s*(\d{1,2})\s*[hg:.]\s*(\d{2})?\s*', re.I)


def clock_range(label):
    """Đọc "17h30 – 20h30" thành (phút bắt đầu, phút kết thúc). Cách ghi khác của TKB cũ trả None (giữ nguyên chữ)."""
    match = CLOCK_RANGE.fullmatch(label or '')
    if not match:
        return None
    h1, m1, h2, m2 = (int(v or 0) for v in match.groups())
    if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
        return None
    return h1 * 60 + m1, h2 * 60 + m2


class EditorError(Exception):
    def __init__(self, message, status=400, **extra):
        super().__init__(message)
        self.status = status
        self.extra = extra


class GroupForm(forms.Form):
    group_code = forms.RegexField(r'^[\w.-]+$', max_length=50, label='Mã nhóm',
                                  error_messages={'invalid': 'Dùng chữ, số, dấu chấm, gạch ngang hoặc gạch dưới.'})
    subject_name = forms.CharField(max_length=255, required=False, label='Tên môn')
    subject_code = forms.CharField(max_length=50, required=False, label='Mã môn')
    capacity = forms.IntegerField(min_value=1, label='Sĩ số', max_value=2147483647)
    active = forms.TypedChoiceField(choices=[('1', 'Hoạt động'), ('0', 'Dự phòng')],
                                    coerce=lambda v: v == '1', label='Trạng thái')
    learning_mode = forms.ChoiceField(choices=LearningMode.choices, label='Hình thức')

    def clean_group_code(self):
        return _group_code(self.cleaned_data['group_code'])

    def __init__(self, data, campaign):
        super().__init__(data)
        if not campaign.mode_based:
            self.fields.pop('learning_mode')


class ClassScheduleForm(forms.Form):
    time_label = forms.CharField(required=False, max_length=60, label='Khung giờ')
    day_of_week = forms.IntegerField(label='Thứ', min_value=2, max_value=8)
    start_period = forms.IntegerField(label='Tiết bắt đầu', min_value=1, max_value=13)
    number_of_periods = forms.IntegerField(label='Số tiết', min_value=1, max_value=13)
    room = forms.CharField(label='Phòng', required=False, max_length=100)
    start_date = forms.DateField(label='Ngày bắt đầu', input_formats=['%Y-%m-%d', '%d/%m/%Y'])
    end_date = forms.DateField(label='Ngày kết thúc', input_formats=['%Y-%m-%d', '%d/%m/%Y'])

    def clean_time_label(self):
        label = ' '.join(self.cleaned_data['time_label'].split())
        hours = clock_range(label)
        if hours and hours[1] <= hours[0]:
            raise forms.ValidationError('Giờ kết thúc phải sau giờ bắt đầu.')
        return label

    def clean(self):
        cleaned = super().clean()
        sp, n = cleaned.get('start_period'), cleaned.get('number_of_periods')
        sd, ed = cleaned.get('start_date'), cleaned.get('end_date')
        if sp and n and sp + n - 1 > 13:
            self.add_error('number_of_periods', 'Buổi học không được vượt quá tiết 13.')
        if sd and ed and ed < sd:
            self.add_error('end_date', 'Ngày kết thúc phải từ ngày bắt đầu trở đi.')
        return cleaned


def first_error(form):
    field, errors = next(iter(form.errors.items()))
    label = form.fields[field].label if field in form.fields else 'Dữ liệu'
    return f'{label or "Dữ liệu"} · {errors[0]}'


def state(group):
    data = {name: getattr(group, name) for name in GroupForm.base_fields}
    data['active'] = '1' if group.active else '0'
    data['lessons'] = list(group.schedules.order_by('day_of_week', 'start_period', 'pk')
                           .values(*ClassScheduleForm.base_fields))
    raw = json.dumps([group.pk, data], cls=DjangoJSONEncoder, sort_keys=True)
    data['version'] = hashlib.sha256(raw.encode()).hexdigest()
    data['registered'] = group.registrations.count()
    data['id'] = group.pk
    for item in data['lessons']:
        for k in ('start_date', 'end_date'):
            item[k] = item[k].isoformat() if item[k] else ''
    return data


def parse_lessons(value):
    try:
        raw = json.loads(value) if isinstance(value, str) else value
    except (ValueError, TypeError):
        raise ValueError('Không đọc được lịch học.')
    if not isinstance(raw, list):
        raise ValueError('Danh sách buổi học không hợp lệ.')
    rows = []
    for i, row in enumerate(raw, 1):
        if not isinstance(row, dict) or any(type(v) not in (str, int, type(None)) for v in row.values()):
            raise ValueError(f'Buổi {i} không hợp lệ.')
        form = ClassScheduleForm(row)
        if not form.is_valid():
            raise ValueError(f'Buổi {i} · {first_error(form)}')
        item = form.cleaned_data
        weekday = item['day_of_week'] - 2

        def has_class(start, end):
            return (end - start).days >= (weekday - start.weekday()) % 7
        if not has_class(item['start_date'], item['end_date']):
            raise ValueError(f'Buổi {i} không có ngày học đúng thứ trong khoảng đã chọn.')
        for j, prev in enumerate(rows, 1):
            if prev['day_of_week'] != item['day_of_week']:
                continue
            start, end = max(prev['start_date'], item['start_date']), min(prev['end_date'], item['end_date'])
            if (start <= end and has_class(start, end)
                    and prev['start_period'] < item['start_period'] + item['number_of_periods']
                    and item['start_period'] < prev['start_period'] + prev['number_of_periods']):
                raise ValueError(f'Buổi {i} trùng tiết với buổi {j} trong cùng nhóm.')
        rows.append(item)
    return sorted(rows, key=lambda r: (r['day_of_week'], r['start_period']))


def _touch(campaign):
    campaign.save(update_fields=['updated_at'])


@transaction.atomic
def apply(campaign_id, data, group_id=None):
    """data: action (create | edit | copy | delete), version, các trường nhóm, lessons (JSON), confirm_*.
    Trả về (thông báo, dữ liệu)."""
    campaign = Campaign.objects.select_for_update().get(pk=campaign_id)
    if campaign.phan_lop_xong:
        raise EditorError('Đợt đã kết thúc phân lớp.', 409)
    group = original = None
    if group_id is not None:
        group = campaign.groups.select_for_update().filter(pk=group_id).first()
        if not group:
            raise EditorError('Không tìm thấy nhóm.', 404)
        original = state(group)
        if data.get('version') != original['version']:
            raise EditorError('Nhóm đã thay đổi. Đóng cửa sổ rồi mở lại để lấy dữ liệu mới.', 409)

    action = data.get('action')
    if group and action == 'delete':
        if original['registered']:
            raise EditorError('Nhóm đang có sinh viên. Không thể xóa.', 409)
        if data.get('confirm_delete') != 'yes':
            raise EditorError('Cần xác nhận xóa nhóm.')
        label = group.group_code
        group.delete()
        _touch(campaign)
        return f'Đã xóa Nhóm {label} và các buổi học của nhóm.', {'deleted': True}

    if action not in (('edit', 'copy') if group else ('create',)):
        raise EditorError('Thao tác không phù hợp.')
    editing = action == 'edit'
    form = GroupForm(data, campaign)
    if not form.is_valid():
        raise EditorError(first_error(form))
    fields = form.cleaned_data
    fields.setdefault('learning_mode', '')
    existing = campaign.groups.all()
    if editing:
        existing = existing.exclude(pk=group.pk)
    code = fields['group_code']
    if any(_group_code(other).casefold() == code.casefold() for other in existing.values_list('group_code', flat=True)):
        raise EditorError(f'Mã nhóm {code} đã có trong đợt này.')
    count = original['registered'] if editing else 0
    if count and (not fields['active'] or fields['learning_mode'] != group.learning_mode):
        raise EditorError('Không thể chuyển nhóm có sinh viên sang dự phòng hoặc đổi hình thức học.', 409)
    if count > fields['capacity'] and (campaign.mode_based or fields['capacity'] < group.capacity):
        raise EditorError(f'Đã có {count} sinh viên. Không thể giảm sĩ số xuống dưới {count}.', 409)
    try:
        lessons = parse_lessons(data.get('lessons') or '[]')
    except ValueError as exc:
        raise EditorError(str(exc))
    if not lessons and (fields['active'] or count):
        raise EditorError('Nhóm hoạt động phải có ít nhất một buổi học. Chọn Dự phòng nếu chưa có lịch.')
    compare = [{**r, 'start_date': r['start_date'].isoformat(), 'end_date': r['end_date'].isoformat()} for r in lessons]
    changed = not editing or compare != original['lessons']
    if changed and count and data.get('confirm_schedule') != 'yes':
        raise EditorError(f'Thay đổi lịch của Nhóm {group.group_code} sẽ áp dụng cho {count} sinh viên đang đăng ký. '
                          'Lưu lịch mới?', 409, confirm_schedule=True)
    if editing:
        for name, value in fields.items():
            setattr(group, name, value)
        group.save(update_fields=list(fields))
    else:
        group = campaign.groups.create(**fields)
    if changed:
        group.schedules.all().delete()
        ClassSchedule.objects.bulk_create([ClassSchedule(group=group, **item) for item in lessons])
    _touch(campaign)
    verb = {'edit': 'cập nhật', 'copy': 'sao chép sang', 'create': 'tạo'}[action]
    return f'Đã {verb} Nhóm {code} · {count}/{group.capacity} sinh viên.', {'id': group.pk, 'registered': count}
