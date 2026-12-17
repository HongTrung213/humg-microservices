import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ============================================
# FIX M1: Auto-create logs dir
# ============================================
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(exist_ok=True)

try:
    from dotenv import load_dotenv
    env_path = BASE_DIR / '.env'
    if env_path.exists():
        load_dotenv(env_path)
except:
    pass

SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-CHANGE-ME-IN-PRODUCTION-636119')
DEBUG = os.getenv("DEBUG", "False") == "True"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    'social_django',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',          # thÃªm dÃ²ng nÃ y
    'proxy',
    'users.apps.UsersConfig',                
]

MIDDLEWARE = [
    'social_django.middleware.SocialAuthExceptionMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # Thêm ngay sau SecurityMiddleware
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',  # Táº M Táº®T
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'gateway.security.BatDoiMatKhauMiddleware',          # tài khoản mật khẩu yếu / mật khẩu tạm phải đổi trước
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'gateway.audit.AuditLogMiddleware',
]

ROOT_URLCONF = 'gateway.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'gateway.access.context',
            ],
            'libraries': {
                'avatar_filters': 'gateway.templatetags.avatar_filters',
            },
            # Filter `date`/`time` đọc được chuỗi ngày trả về từ API microservice
            'builtins': ['gateway.templatetags.humg_builtins'],
        },
    },
]

WSGI_APPLICATION = 'gateway.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'humg_gateway'),
        'USER': os.getenv('DB_USER', 'humg_gateway'),
        'PASSWORD': os.getenv('DB_PASSWORD', 'gateway_pwd_2026'),
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
        'CONN_MAX_AGE': 600,
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': {
            'connect_timeout': 10,
        },
    }
}

# Quy tắc mật khẩu – dùng khi đổi / đặt mật khẩu và khi kiểm tra mật khẩu yếu lúc đăng nhập (gateway/security.py)
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
    {'NAME': 'gateway.security.HumgPasswordValidator'},
]

LANGUAGE_CODE = 'vi'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# CORS_ALLOW_ALL_ORIGINS = True  # T?T vì b?o m?t

from datetime import timedelta

REST_FRAMEWORK = {
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.AllowAny',
    ],
    # Không dùng BasicAuthentication mặc định của DRF: đoán mật khẩu qua đó sẽ né được khoá tạm khi sai nhiều lần
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
}

# Khoá ký JWT DÙNG CHUNG cho cả 8 service (token do Gateway cấp phải được mọi service chấp nhận).
# Mặc định giống nhau kể cả khi thiếu .env; production: đặt JWT_SIGNING_KEY giống nhau trong .env của 8 service.
SIMPLE_JWT = {
    'SIGNING_KEY': os.getenv('JWT_SIGNING_KEY', 'humg-microservices-jwt-shared-key-2026'),
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
}

# ThÃªm vÃ o cuá»‘i file settings.py
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv('CSRF_TRUSTED_ORIGINS', 'http://localhost:8000,http://127.0.0.1:8000').split(',') if o.strip()]
# Tên thống nhất của đơn vị (dùng trên mọi giao diện, tiêu đề trang, email). Đổi được qua .env.
TEN_TRUNG_TAM = os.getenv('TEN_TRUNG_TAM', 'Trung tâm Ngoại ngữ - Tin học HUMG')
TEN_TIENG_ANH = os.getenv('TEN_TIENG_ANH', 'HUMG Centre for Foreign Languages and Informatics')
TEN_VIET_TAT = os.getenv('TEN_VIET_TAT', 'CFI HUMG')          # tên viết tắt = tên thương hiệu

# Liên hệ hiển thị trên cổng sinh viên (thanh trên cùng, trang chủ, chân trang)
TT_DIA_CHI = os.getenv('TT_DIA_CHI', 'Số 18 Phố Viên, Đông Ngạc, Hà Nội')
TT_VAN_PHONG = os.getenv('TT_VAN_PHONG', 'Tầng 4, nhà C (5 tầng), Khu A, Trường Đại học Mỏ – Địa chất')
TT_DIEN_THOAI = os.getenv('TT_DIEN_THOAI', '034.245.3637')
TT_EMAIL = os.getenv('TT_EMAIL', 'cfi@humg.edu.vn')
# Trang "Quên mật khẩu": link đặt lại mật khẩu email trường (Microsoft 365). Để trống nếu Trường không bật
# tự đặt lại mật khẩu trên Microsoft – khi đó trang chỉ hướng dẫn liên hệ bộ phận quản lý email của Trường.
MS_DAT_LAI_MAT_KHAU_URL = os.getenv('MS_DAT_LAI_MAT_KHAU_URL', 'https://passwordreset.microsoftonline.com/')

# Hệ thống tra cứu kết quả thi của Trung tâm (kqt.cfi.humg.edu.vn).
#  - KQT_URL: trang tra cứu; sinh viên bấm "Tra cứu" sẽ được chuyển sang đây.
#  - KQT_API_URL + KQT_API_KEY: API chỉ đọc do bên kqt cấp, dùng để hiện lịch thi / kết quả trong hồ sơ sinh viên.
#    Để trống KQT_API_URL = chưa kết nối, cổng sinh viên dùng dữ liệu nhập trên phần mềm như trước.
KQT_URL = os.getenv('KQT_URL', 'https://kqt.cfi.humg.edu.vn')
KQT_API_URL = os.getenv('KQT_API_URL', '')
KQT_API_KEY = os.getenv('KQT_API_KEY', '')
KQT_TIMEOUT = float(os.getenv('KQT_TIMEOUT', '5'))
KQT_CACHE_GIAY = int(os.getenv('KQT_CACHE_GIAY', '300'))

# ===== CHỨNG CHỈ =====
# Quy trình hiện hành: sinh viên nộp đơn + chứng chỉ trực tiếp tại Trung tâm -> Trung tâm tổng hợp, trình Hiệu trưởng
# duyệt -> danh sách đã duyệt được nhập vào phần mềm. Sinh viên KHÔNG nộp chứng chỉ online (False).
# Đặt True để mở lại biểu mẫu nộp chứng chỉ online trên cổng sinh viên.
SV_NOP_CHUNG_CHI_ONLINE = os.getenv('SV_NOP_CHUNG_CHI_ONLINE', 'False') == 'True'

STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}



# MEDIA FILES
MEDIA_URL = '/media/'
MEDIA_ROOT = Path(os.getenv('MEDIA_ROOT', str(BASE_DIR.parent / '_media')))
AUTHENTICATION_BACKENDS = (
    'gateway.ms_auth.HumgMicrosoftOAuth2',
    'django.contrib.auth.backends.ModelBackend',
)
# ===== ĐĂNG NHẬP MICROSOFT 365 (xem gateway/ms_auth.py) =====
SOCIAL_AUTH_MICROSOFT_GRAPH_KEY = os.getenv('MS_CLIENT_ID', '')
SOCIAL_AUTH_MICROSOFT_GRAPH_SECRET = os.getenv('MS_CLIENT_SECRET', '')
SOCIAL_AUTH_MICROSOFT_GRAPH_WHITELISTED_DOMAINS = [
    d.strip() for d in (os.getenv('MS_STUDENT_DOMAIN', 'student.humg.edu.vn') + ',' +
                        os.getenv('MS_STAFF_DOMAINS', 'humg.edu.vn')).split(',') if d.strip()]
SOCIAL_AUTH_REDIRECT_IS_HTTPS = os.getenv('SOCIAL_AUTH_REDIRECT_IS_HTTPS', 'False') == 'True'
SOCIAL_AUTH_LOGIN_REDIRECT_URL = '/sau-dang-nhap/'
SOCIAL_AUTH_LOGIN_ERROR_URL = '/dang-nhap/'
SOCIAL_AUTH_RAISE_EXCEPTIONS = False
SOCIAL_AUTH_PROTECTED_USER_FIELDS = ['username', 'email', 'first_name', 'last_name']
SOCIAL_AUTH_CLEAN_USERNAMES = False

LOGIN_URL = '/dang-nhap/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/'

SOCIAL_AUTH_PIPELINE = (
    'social_core.pipeline.social_auth.social_details',
    'social_core.pipeline.social_auth.social_uid',
    'social_core.pipeline.social_auth.auth_allowed',
    'social_core.pipeline.social_auth.social_user',
    'gateway.ms_auth.phan_loai_tai_khoan',
    'social_core.pipeline.user.get_username',
    'social_core.pipeline.user.create_user',
    'social_core.pipeline.social_auth.associate_user',
    'social_core.pipeline.social_auth.load_extra_data',
    'social_core.pipeline.user.user_details',
    'gateway.ms_auth.dong_bo_ho_so',
)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'file': {
            'level': 'ERROR',
            'class': 'logging.FileHandler',
            'filename': LOG_DIR / 'error.log',
            'formatter': 'verbose',
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
    },
    'root': {
        'handlers': ['console', 'file'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['file'],
            'level': 'ERROR',
            'propagate': True,
        },
        'requests': {
            'handlers': ['file'],
            'level': 'ERROR',
            'propagate': True,
        },
    },
}
CORS_ALLOWED_ORIGINS = os.getenv('CORS_ALLOWED_ORIGINS', 'http://localhost:3000,http://localhost:8000').split(',')

# ===== B?O M?T COOKIE & HEADER =====
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
CSRF_TRUSTED_ORIGINS = os.getenv('CSRF_TRUSTED_ORIGINS', 'http://localhost:8000').split(',')

# Chạy test nhanh không cần PostgreSQL:  DJANGO_TEST_SQLITE=1 python manage.py test
if os.getenv('DJANGO_TEST_SQLITE') == '1':
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
    STORAGES = {'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
                'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}

# Máy demo: CSDL SQLite riêng trong thư mục DEMO_DB_DIR, không đụng CSDL thật (scripts/demo/chay_demo.ps1)
if os.getenv('DEMO_DB_DIR') and os.getenv('DJANGO_TEST_SQLITE') != '1':
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3',
                             'NAME': str(Path(os.getenv('DEMO_DB_DIR')) / 'gateway.sqlite3')}}
    STORAGES = {'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
                'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
