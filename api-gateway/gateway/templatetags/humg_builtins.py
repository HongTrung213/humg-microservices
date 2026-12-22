# -*- coding: utf-8 -*-
"""
Filter dùng chung cho mọi template (đăng ký trong TEMPLATES['OPTIONS']['builtins']).

Dữ liệu lấy từ các microservice qua API là JSON, nên ngày giờ về dạng chuỗi
("2026-11-18", "2026-11-18T11:23:14+07:00", "29/11/2026"). Filter `date`
mặc định của Django trả về chuỗi rỗng với giá trị kiểu str, làm các cột ngày
trên giao diện bị trống. Bản ở đây đọc được chuỗi ngày rồi chuyển cho filter
gốc của Django; với giá trị date/datetime thì hành vi không đổi.
"""
from datetime import date as _date, datetime as _datetime

from django import template
from django.template.defaultfilters import date as _django_date, time as _django_time
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

register = template.Library()

_TEXT_FORMATS = ('%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d')


def to_datetime(value):
    """Chuyển chuỗi ngày/giờ từ API thành date hoặc datetime (None nếu không đọc được)."""
    if isinstance(value, (_date, _datetime)):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        parsed = parse_datetime(text)
        if parsed is None:
            parsed = parse_date(text)
    except ValueError:
        parsed = None
    if parsed is None:
        for fmt in _TEXT_FORMATS:
            try:
                parsed = _datetime.strptime(text, fmt)
                if fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d'):
                    parsed = parsed.date()
                break
            except ValueError:
                continue
    if isinstance(parsed, _datetime) and timezone.is_aware(parsed):
        parsed = timezone.localtime(parsed)
    return parsed


@register.filter(expects_localtime=True, is_safe=False)
def date(value, arg=None):
    """Như filter `date` của Django nhưng nhận được cả chuỗi ngày từ API."""
    if isinstance(value, str):
        parsed = to_datetime(value)
        if parsed is None:
            return ''
        value = parsed
    return _django_date(value, arg)


@register.filter(expects_localtime=True, is_safe=False)
def time(value, arg=None):
    """Như filter `time` của Django nhưng nhận được cả chuỗi giờ từ API."""
    if isinstance(value, str):
        parsed = to_datetime(value)
        if not isinstance(parsed, _datetime):
            return ''
        value = parsed
    return _django_time(value, arg)


@register.filter
def to_date(value):
    """Ép chuỗi ngày từ API thành đối tượng date/datetime (dùng với so sánh, timesince...)."""
    parsed = to_datetime(value)
    return parsed if parsed is not None else value


@register.filter
def media_url(value):
    """URL tệp do service trả về (vd http://student-service:8001/media/avatars/a.jpg) -> /media/avatars/a.jpg
    để trình duyệt tải qua Gateway (service nội bộ không mở ra ngoài)."""
    s = str(value or '')
    i = s.find('/media/')
    return s[i:] if i >= 0 else s


@register.filter
def dung_luong(value):
    """Số byte -> '850 KB', '1,2 MB' (dấu phẩy thập phân kiểu Việt Nam)."""
    try:
        n = float(value or 0)
    except (TypeError, ValueError):
        return ''
    for don_vi in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or don_vi == 'TB':
            if don_vi in ('B', 'KB'):
                return f'{n:.0f} {don_vi}'
            return f'{n:.1f}'.replace('.', ',').replace(',0', '') + f' {don_vi}'
        n /= 1024
    return ''


_BIEU_TUONG = (
    (('pdf',), 'fa-file-pdf', 'is-pdf'),
    (('doc', 'docx', 'odt', 'rtf', 'txt'), 'fa-file-word', 'is-word'),
    (('xls', 'xlsx', 'ods', 'csv'), 'fa-file-excel', 'is-excel'),
    (('ppt', 'pptx', 'odp'), 'fa-file-powerpoint', 'is-ppt'),
    (('jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg'), 'fa-file-image', 'is-image'),
    (('zip', 'rar', '7z', 'gz', 'tar'), 'fa-file-zipper', 'is-zip'),
    (('mp3', 'wav', 'm4a'), 'fa-file-audio', 'is-media'),
    (('mp4', 'webm'), 'fa-file-video', 'is-media'),
)


@register.filter
def bieu_tuong_tep(ten):
    """Tên tệp -> 'fa-file-pdf is-pdf' (lớp Font Awesome + lớp màu)."""
    duoi = str(ten or '').rsplit('.', 1)[-1].lower() if '.' in str(ten or '') else ''
    for ds, icon, mau in _BIEU_TUONG:
        if duoi in ds:
            return f'{icon} {mau}'
    return 'fa-file is-other'


@register.filter
def duoi_tep(ten):
    s = str(ten or '')
    return s.rsplit('.', 1)[-1].upper() if '.' in s else ''
