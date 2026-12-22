"""Gửi cảnh báo chuẩn đầu ra hàng loạt (dùng chung cho API và lệnh định kỳ)."""
import logging
import threading
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.mail import get_connection, EmailMessage
from django.db import close_old_connections
from django.utils import timezone

from .models import CanhBao

logger = logging.getLogger(__name__)


class _SafeDict(dict):
    def __missing__(self, key):
        return '{' + key + '}'


def render(template, sv):
    ly_do = sv.get('ly_do') or sv.get('ly_do_nguy_co') or []
    if isinstance(ly_do, str):
        ly_do = [ly_do]
    ctx = _SafeDict(
        ho_ten=sv.get('ho_ten', ''), ma_sv=sv.get('ma_sv', ''), lop=sv.get('lop') or '',
        khoa_hoc=sv.get('khoa_hoc') or '', khoa=sv.get('ten_khoa') or sv.get('khoa') or '',
        ly_do='\n'.join(f'- {x}' for x in ly_do) or '- Chưa hoàn thành chuẩn đầu ra',
        ngoai_ngu=sv.get('trang_thai_nn_label', ''), cntt=sv.get('trang_thai_th_label', ''),
    )
    try:
        return str(template or '').format_map(ctx)
    except (ValueError, IndexError):
        return str(template or '')


def create_warnings(students, tieu_de, noi_dung, gui_email=True, dedupe_days=7, nguoi_gui='', tu_dong=False):
    """Tạo bản ghi cảnh báo (bỏ qua SV đã được cảnh báo trong dedupe_days ngày) rồi gửi email nền."""
    since = timezone.now() - timedelta(days=dedupe_days or 0)
    recent = set()
    if dedupe_days:
        recent = set(CanhBao.objects.filter(created_at__gte=since).values_list('sinh_vien_id', flat=True))
    dot = uuid.uuid4().hex[:12]
    objs, skipped = [], 0
    for sv in students:
        sid = sv.get('id') or sv.get('sinh_vien_id')
        if not sid:
            continue
        if sid in recent:
            skipped += 1
            continue
        recent.add(sid)
        ly_do = sv.get('ly_do_nguy_co') or sv.get('ly_do') or []
        objs.append(CanhBao(
            sinh_vien_id=sid, ma_sv=sv.get('ma_sv', ''), ho_ten=sv.get('ho_ten', ''),
            email=sv.get('email_truong') or sv.get('email') or sv.get('email_ca_nhan') or '',
            tieu_de=render(tieu_de, sv)[:200], noi_dung=render(noi_dung, sv),
            ly_do='; '.join(ly_do) if isinstance(ly_do, list) else str(ly_do),
            muc_do=sv.get('muc_do') or 'MEDIUM', gui_email=gui_email, dot_gui=dot,
            nguoi_gui=nguoi_gui, tu_dong=tu_dong,
        ))
    CanhBao.objects.bulk_create(objs, batch_size=500)
    if gui_email and objs:
        if getattr(settings, 'WARNING_EMAIL_SYNC', False):
            send_batch(dot)
        else:
            threading.Thread(target=send_batch, args=(dot,), daemon=True).start()
    return {'dot_gui': dot, 'created': len(objs), 'skipped': skipped}


def send_batch(dot):
    """Gửi email cho một lượt cảnh báo (chạy nền). Lỗi từng thư được ghi vào loi_gui."""
    close_old_connections()
    try:
        conn = get_connection()
        sender = getattr(settings, 'DEFAULT_FROM_EMAIL', None) or getattr(settings, 'EMAIL_HOST_USER', '') or 'no-reply@humg.edu.vn'
        for cb in CanhBao.objects.filter(dot_gui=dot, gui_email=True, da_gui=False):
            if not cb.email:
                cb.loi_gui = 'Không có email'
                cb.save(update_fields=['loi_gui'])
                continue
            try:
                EmailMessage(cb.tieu_de, cb.noi_dung, sender, [cb.email], connection=conn).send()
                cb.da_gui, cb.ngay_gui, cb.loi_gui = True, timezone.now(), ''
            except Exception as exc:  # noqa: BLE001
                cb.loi_gui = str(exc)[:250]
            cb.save(update_fields=['da_gui', 'ngay_gui', 'loi_gui'])
    except Exception:  # noqa: BLE001
        logger.exception('Gửi email cảnh báo lỗi (lượt %s)', dot)
    finally:
        close_old_connections()
