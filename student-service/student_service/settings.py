import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ============================================
# FIX M1: Auto-create logs dir
# ============================================
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(exist_ok=True)

# Load .env m?t cách an toàn, n?u l?i thì b? qua
try:
    from dotenv import load_dotenv
    env_path = BASE_DIR / '.env'
    if env_path.exists():
        load_dotenv(env_path)
except Exception:
    pass

SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-CHANGE-ME-IN-PRODUCTION-556295')
DEBUG = os.getenv("DEBUG", "False") == "True"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'students',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'student_service.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'student_service.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'humg_student'),
        'USER': os.getenv('DB_USER', 'humg_student'),
        'PASSWORD': os.getenv('DB_PASSWORD', 'student_pwd_2026'),
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
        'CONN_MAX_AGE': 600,
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': {
            'connect_timeout': 10,
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'vi'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# CORS_ALLOW_ALL_ORIGINS = True  # T?T vì b?o m?t

from datetime import timedelta

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['students.authentication.CustomJWTAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': [
        'students.authentication.HumgAccessPolicy',
    ]
}

# Khoá ký JWT DÙNG CHUNG cho cả 8 service (token do Gateway cấp phải được mọi service chấp nhận).
# Mặc định giống nhau kể cả khi thiếu .env; production: đặt JWT_SIGNING_KEY giống nhau trong .env của 8 service.
# Đường dẫn API được GET không cần token (dữ liệu công khai). Mọi API khác cần token hợp lệ.
PUBLIC_READ_PATTERNS = [r'^/api/(khoa|nganh|khoa-hoc|hoc-ky)/']

SIMPLE_JWT = {
    'SIGNING_KEY': os.getenv('JWT_SIGNING_KEY', 'humg-microservices-jwt-shared-key-2026'),
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
}
# URL c?a Exam Service
EXAM_SERVICE_URL = os.getenv('EXAM_SERVICE_URL', 'http://127.0.0.1:8003/api/')
CERTIFICATE_SERVICE_URL = os.getenv('CERTIFICATE_SERVICE_URL', 'http://127.0.0.1:8004/api/')
TRAINING_SERVICE_URL = os.getenv('TRAINING_SERVICE_URL', 'http://127.0.0.1:8002/api/')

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
CORS_ALLOWED_ORIGINS = os.getenv('CORS_ALLOWED_ORIGINS', 'http://localhost:3000,http://127.0.0.1:8000').split(',')

# ===== B?O M?T COOKIE & HEADER =====
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
CSRF_TRUSTED_ORIGINS = os.getenv('CSRF_TRUSTED_ORIGINS', 'http://127.0.0.1:8000').split(',')

MEDIA_ROOT = os.getenv('MEDIA_ROOT', str(BASE_DIR.parent / '_media'))

MEDIA_URL = '/media/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Chạy test nhanh không cần PostgreSQL:  DJANGO_TEST_SQLITE=1 python manage.py test
if os.getenv('DJANGO_TEST_SQLITE') == '1':
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}

# Máy demo: CSDL SQLite riêng trong thư mục DEMO_DB_DIR, không đụng CSDL thật (scripts/demo/chay_demo.ps1)
if os.getenv('DEMO_DB_DIR') and os.getenv('DJANGO_TEST_SQLITE') != '1':
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3',
                             'NAME': str(Path(os.getenv('DEMO_DB_DIR')) / 'student.sqlite3')}}
