"""Cảnh báo khi chạy với khoá bí mật mặc định (ai có mã nguồn đều ký được JWT giả -> chiếm quyền quản trị).
- `runserver` / `check`: cảnh báo (W001).
- `check --deploy` (Docker chạy trước gunicorn): LỖI, không cho khởi động."""
from django.conf import settings
from django.core.checks import Error, Tags, Warning, register

KHOA_MAU = {'', 'humg-microservices-jwt-shared-key-2026', 'doi-thanh-chuoi-ngau-nhien-khac', 'doi-thanh-chuoi-ngau-nhien-dai'}


def _van_de():
    loi = []
    if (getattr(settings, 'SIMPLE_JWT', {}) or {}).get('SIGNING_KEY', '') in KHOA_MAU:
        loi.append('JWT_SIGNING_KEY đang là giá trị mặc định / mẫu')
    sk = settings.SECRET_KEY or ''
    if sk in KHOA_MAU or sk.startswith('django-insecure'):
        loi.append('SECRET_KEY đang là giá trị mặc định / mẫu')
    return loi


@register(Tags.security)
def canh_bao_khoa_mac_dinh(app_configs, **kwargs):
    return [Warning(f'{x}. Đặt chuỗi ngẫu nhiên dài trong .env (giống nhau ở cả 8 service với JWT_SIGNING_KEY) '
                    'trước khi đưa lên máy chủ.', id='humg.W001') for x in _van_de()]


@register(Tags.security, deploy=True)
def chan_khoa_mac_dinh(app_configs, **kwargs):
    return [Error(f'{x} – không được triển khai.', hint='python -c "import secrets; print(secrets.token_urlsafe(50))"',
                  id='humg.E001') for x in _van_de()]
