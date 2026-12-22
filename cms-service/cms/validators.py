"""Kiểm tra tệp tải lên CMS: đuôi tệp trong danh sách cho phép, dung lượng, và nội dung đầu tệp (magic bytes)
khớp với đuôi – chặn đổi tên .html/.svg/.exe thành .pdf/.jpg để phát tán mã độc qua cổng thông tin."""
import os

from django.conf import settings
from rest_framework.exceptions import ValidationError

# đuôi -> (nhóm, chữ ký đầu tệp hợp lệ; None = tệp chữ, chỉ cần không chứa byte 0)
DUOI_TEP = {
    'pdf': ('pdf', (b'%PDF',)),
    'jpg': ('anh', (b'\xff\xd8\xff',)), 'jpeg': ('anh', (b'\xff\xd8\xff',)),
    'png': ('anh', (b'\x89PNG\r\n\x1a\n',)),
    'gif': ('anh', (b'GIF87a', b'GIF89a')),
    'webp': ('anh', (b'RIFF',)),
    'doc': ('van_ban', (b'\xd0\xcf\x11\xe0',)), 'xls': ('bang_tinh', (b'\xd0\xcf\x11\xe0',)),
    'ppt': ('trinh_chieu', (b'\xd0\xcf\x11\xe0',)),
    'docx': ('van_ban', (b'PK\x03\x04',)), 'xlsx': ('bang_tinh', (b'PK\x03\x04',)),
    'pptx': ('trinh_chieu', (b'PK\x03\x04',)),
    'odt': ('van_ban', (b'PK\x03\x04',)), 'ods': ('bang_tinh', (b'PK\x03\x04',)),
    'odp': ('trinh_chieu', (b'PK\x03\x04',)),
    'zip': ('nen', (b'PK\x03\x04', b'PK\x05\x06')),
    'rar': ('nen', (b'Rar!\x1a\x07',)),
    '7z': ('nen', (b"7z\xbc\xaf'\x1c",)),
    'txt': ('chu', None), 'csv': ('bang_tinh', None),
    'mp3': ('am_thanh', (b'ID3', b'\xff\xfb', b'\xff\xf3', b'\xff\xf2')),
    'mp4': ('video', None),  # kiểm tra riêng: 'ftyp' ở byte 4
}
ANH = {'jpg', 'jpeg', 'png', 'gif', 'webp'}

MIME = {
    'pdf': 'application/pdf', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png',
    'gif': 'image/gif', 'webp': 'image/webp', 'doc': 'application/msword',
    'xls': 'application/vnd.ms-excel', 'ppt': 'application/vnd.ms-powerpoint',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'odt': 'application/vnd.oasis.opendocument.text', 'ods': 'application/vnd.oasis.opendocument.spreadsheet',
    'odp': 'application/vnd.oasis.opendocument.presentation', 'zip': 'application/zip',
    'rar': 'application/vnd.rar', '7z': 'application/x-7z-compressed', 'txt': 'text/plain',
    'csv': 'text/csv', 'mp3': 'audio/mpeg', 'mp4': 'video/mp4',
}


def gioi_han_mb(ten, mac_dinh):
    try:
        return int(getattr(settings, ten, None) or os.getenv(ten) or mac_dinh)
    except (TypeError, ValueError):
        return mac_dinh


def _duoi(name):
    return os.path.splitext(name or '')[1].lower().lstrip('.')


def _dau_tep(f, n=16):
    pos = f.tell() if hasattr(f, 'tell') else 0
    f.seek(0)
    head = f.read(n)
    f.seek(pos)
    return head


def kiem_tra_tep(f, max_mb=None):
    """Trả về (duoi, mime). Sai thì raise ValidationError với thông báo tiếng Việt."""
    max_mb = max_mb or gioi_han_mb('CMS_MAX_FILE_MB', 20)
    ten = getattr(f, 'name', '') or ''
    duoi = _duoi(ten)
    if duoi not in DUOI_TEP:
        raise ValidationError(f'“{ten}”: không hỗ trợ loại tệp .{duoi or "?"}. '
                              f'Cho phép: {", ".join(sorted(DUOI_TEP))}.')
    if f.size > max_mb * 1024 * 1024:
        raise ValidationError(f'“{ten}”: dung lượng {f.size / 1048576:.1f} MB vượt giới hạn {max_mb} MB.')
    if f.size == 0:
        raise ValidationError(f'“{ten}”: tệp rỗng.')
    _, chu_ky = DUOI_TEP[duoi]
    head = _dau_tep(f, 4096 if chu_ky is None else 16)
    if duoi == 'mp4':
        ok = head[4:8] == b'ftyp'
    elif chu_ky is None:
        ok = b'\x00' not in head
    else:
        ok = any(head.startswith(sig) for sig in chu_ky)
        if ok and duoi == 'webp':
            ok = head[8:12] == b'WEBP'
    if not ok:
        raise ValidationError(f'“{ten}”: nội dung tệp không đúng định dạng .{duoi} (có thể bị đổi đuôi).')
    if duoi in ANH:
        _kiem_tra_anh_pillow(f, ten)
    return duoi, MIME.get(duoi, 'application/octet-stream')


def _kiem_tra_anh_pillow(f, ten):
    try:
        from PIL import Image
        pos = f.tell()
        f.seek(0)
        Image.open(f).verify()
        f.seek(pos)
    except Exception:
        raise ValidationError(f'“{ten}”: ảnh bị hỏng hoặc không đọc được.')


def kiem_tra_anh(f, max_mb=None):
    """Ảnh bìa / ảnh chèn vào nội dung: chỉ JPG, PNG, WEBP, GIF."""
    max_mb = max_mb or gioi_han_mb('CMS_MAX_IMAGE_MB', 5)
    ten = getattr(f, 'name', '') or ''
    if _duoi(ten) not in ANH:
        raise ValidationError(f'“{ten}”: chỉ nhận ảnh JPG, PNG, WEBP hoặc GIF.')
    return kiem_tra_tep(f, max_mb)
