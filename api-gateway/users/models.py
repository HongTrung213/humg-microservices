from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    ROLE_CHOICES = (
        ('admin', 'Quản trị hệ thống'),
        ('staff', 'Cán bộ Trung tâm NN-TH'),
        ('teacher', 'Cố vấn học tập / Giảng viên'),
        ('khoa', 'Cán bộ khoa'),
        ('phong_dt', 'Phòng Đào tạo'),
        ('ctsv', 'Phòng CTCT-SV'),
        ('student', 'Sinh viên'),
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='student')
    # Phạm vi dữ liệu: cán bộ khoa thấy SV của khoa; CVHT thấy SV các lớp phụ trách
    khoa_id = models.IntegerField('Khoa (id ở Student Service)', null=True, blank=True)
    ten_khoa = models.CharField('Tên khoa', max_length=200, blank=True, default='')
    lop_phu_trach = models.CharField('Lớp phụ trách (cách nhau bởi dấu phẩy)', max_length=1000, blank=True, default='')
    # Tài khoản sinh viên: MSSV gắn với hồ sơ ở Student Service
    ma_sv = models.CharField('MSSV', max_length=20, blank=True, default='', db_index=True)
    dang_nhap_microsoft = models.BooleanField('Đăng nhập bằng Microsoft 365', default=False)
    phai_doi_mat_khau = models.BooleanField('Phải đổi mật khẩu khi đăng nhập', default=False)

    # Thông tin cá nhân
    phone = models.CharField('Số điện thoại', max_length=20, blank=True, default='')
    address = models.CharField('Địa chỉ', max_length=255, blank=True, default='')
    date_of_birth = models.DateField('Ngày sinh', null=True, blank=True)
    bio = models.TextField('Giới thiệu', blank=True, default='')

    # Ảnh đại diện (lưu vào media/avatars/)
    avatar = models.ImageField(
        'Ảnh đại diện',
        upload_to='avatars/%Y/%m/',
        null=True,
        blank=True,
        default=None,
    )

    # Metadata
    last_login_ip = models.GenericIPAddressField('IP đăng nhập cuối', null=True, blank=True)
    last_login_at = models.DateTimeField('Đăng nhập lúc', null=True, blank=True)

    created_at = models.DateTimeField('Ngày tạo', auto_now_add=True, null=True)
    updated_at = models.DateTimeField('Cập nhật', auto_now=True, null=True)

    class Meta:
        verbose_name = 'Hồ sơ người dùng'
        verbose_name_plural = 'Hồ sơ người dùng'

    def __str__(self):
        return f"{self.user.username} - {self.get_role_display()}"

    @property
    def avatar_url(self):
        """Trả về URL ảnh đại diện hoặc ảnh mặc định."""
        if self.avatar and hasattr(self.avatar, 'url'):
            return self.avatar.url
        return '/static/html/assets/img/humg-avatar-default.svg'

    @property
    def display_name(self):
        """Tên hiển thị ưu tiên."""
        full = self.user.get_full_name()
        return full if full.strip() else self.user.username


class UserActivity(models.Model):
    """Log hoạt động của người dùng."""
    ACTION_CHOICES = (
        ('login', 'Đăng nhập'),
        ('logout', 'Đăng xuất'),
        ('update_profile', 'Cập nhật hồ sơ'),
        ('change_password', 'Đổi mật khẩu'),
        ('upload_avatar', 'Cập nhật ảnh đại diện'),
        ('other', 'Khác'),
    )

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='activities',
        verbose_name='Người dùng',
    )
    action = models.CharField('Hành động', max_length=30, choices=ACTION_CHOICES, default='other')
    description = models.CharField('Mô tả', max_length=255, blank=True, default='')
    ip_address = models.GenericIPAddressField('IP', null=True, blank=True)
    user_agent = models.CharField('User Agent', max_length=255, blank=True, default='')
    created_at = models.DateTimeField('Thời gian', auto_now_add=True)

    class Meta:
        verbose_name = 'Hoạt động'
        verbose_name_plural = 'Hoạt động'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.get_action_display()}"


# Tự động tạo profile khi User được tạo
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if hasattr(instance, 'profile'):
        instance.profile.save()


class NhatKyHeThong(models.Model):
    """Nhật ký thao tác (audit log): ai, làm gì, lúc nào, từ đâu."""
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='nhat_ky')
    username = models.CharField(max_length=150, blank=True, default='')
    vai_tro = models.CharField(max_length=20, blank=True, default='')
    hanh_dong = models.CharField(max_length=40)            # create / update / delete / import / export / login / ...
    duong_dan = models.CharField(max_length=500)
    phuong_thuc = models.CharField(max_length=10, default='POST')
    ten_url = models.CharField(max_length=100, blank=True, default='')
    doi_tuong = models.CharField(max_length=200, blank=True, default='')
    chi_tiet = models.TextField(blank=True, default='')
    ma_trang_thai = models.PositiveSmallIntegerField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    thoi_gian = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-thoi_gian']
        verbose_name = 'Nhật ký hệ thống'
        verbose_name_plural = 'Nhật ký hệ thống'

    def __str__(self):
        return f'{self.thoi_gian:%d/%m/%Y %H:%M} {self.username} {self.hanh_dong} {self.duong_dan}'
