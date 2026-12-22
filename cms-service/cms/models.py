from django.db import models
from django.utils.text import slugify
import bleach
from bleach.css_sanitizer import CSSSanitizer

# ============================================
# WHITELIST HTML + CSS CHO WYSIWYG
# ============================================
ALLOWED_TAGS = [
    'p', 'br', 'b', 'i', 'u', 's', 'sub', 'sup', 'a', 'img', 'div', 'span',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'ul', 'ol', 'li',
    'table', 'thead', 'tbody', 'tfoot', 'tr', 'td', 'th', 'caption',
    'strong', 'em', 'blockquote', 'pre', 'code',
    'hr', 'figure', 'figcaption', 'iframe',
]

# Chỉ nhúng video từ nguồn tin cậy
IFRAME_NGUON = ('https://www.youtube.com/embed/', 'https://www.youtube-nocookie.com/embed/', 'https://player.vimeo.com/video/',
                'https://www.facebook.com/plugins/video.php')


def _iframe_attr(tag, name, value):
    if name == 'src':
        return value.startswith(IFRAME_NGUON)
    return name in ('width', 'height', 'title', 'allowfullscreen', 'frameborder', 'allow', 'style')

ALLOWED_ATTRIBUTES = {
    '*':    ['style', 'class', 'id'],
    'a':    ['href', 'title', 'target', 'rel'],
    'img':  ['src', 'alt', 'title', 'width', 'height', 'style'],
    'td':   ['colspan', 'rowspan', 'style'],
    'th':   ['colspan', 'rowspan', 'scope', 'style'],
    'table':['border', 'cellpadding', 'cellspacing', 'style', 'width'],
    'ol':   ['type', 'start'],
    'iframe': _iframe_attr,
}

# CSS properties được phép trong style=
ALLOWED_CSS = [
    'color', 'background-color', 'background',
    'font-family', 'font-size', 'font-weight', 'font-style',
    'text-align', 'text-decoration', 'text-indent', 'line-height',
    'border', 'border-left', 'border-right', 'border-top', 'border-bottom',
    'border-color', 'border-style', 'border-width', 'border-radius',
    'padding', 'padding-left', 'padding-right', 'padding-top', 'padding-bottom',
    'margin', 'margin-left', 'margin-right', 'margin-top', 'margin-bottom',
    'width', 'height', 'max-width', 'min-width',
    'display', 'vertical-align', 'border-collapse', 'border-spacing', 'white-space', 'word-break', 'opacity',
]

css_sanitizer = CSSSanitizer(allowed_css_properties=ALLOWED_CSS)


def sanitize_html(html):
    """Lọc HTML — cho phép style/font/màu nhưng chặn script."""
    if not html:
        return html
    return bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        css_sanitizer=css_sanitizer,
        strip=True,
        strip_comments=True,
    )


def tao_slug(text, model, pk=None, max_len=200):
    """Slug không dấu cho tiếng Việt (đ -> d), tự thêm -2, -3... nếu trùng."""
    text = (text or '').replace('đ', 'd').replace('Đ', 'D').replace('–', '-').replace('—', '-').replace('/', '-')
    base = slugify(text)[:max_len - 6].strip('-') or 'bai-viet'
    slug, i = base, 2
    while model.objects.filter(slug=slug).exclude(pk=pk).exists():
        slug = f'{base}-{i}'
        i += 1
    return slug


# ============================================
# DANH MỤC BÀI VIẾT
# ============================================
class DanhMuc(models.Model):
    name = models.CharField(max_length=200, verbose_name='Tên danh mục')
    slug = models.SlugField(max_length=200, unique=True, blank=True, verbose_name='Đường dẫn')
    description = models.TextField(blank=True, verbose_name='Mô tả')
    show_on_navbar = models.BooleanField(default=False, verbose_name='Hiện trên menu')
    show_on_homepage = models.BooleanField(default=False, verbose_name='Hiện trang chủ')
    is_active = models.BooleanField(default=True, verbose_name='Kích hoạt')
    thu_tu = models.IntegerField(default=0, verbose_name='Thứ tự')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['thu_tu', 'name']
        verbose_name = 'Danh mục bài viết'
        verbose_name_plural = 'Danh mục bài viết'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or 'danh-muc'
            slug = base
            n = 1
            while DanhMuc.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                n += 1
                slug = f'{base}-{n}'
            self.slug = slug
        super().save(*args, **kwargs)


# ============================================
# BÀI VIẾT
# ============================================
class BaiViet(models.Model):
    tieu_de = models.CharField(max_length=200)
    noi_dung = models.TextField()
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    hinh_anh = models.URLField(blank=True, verbose_name='Ảnh bìa (URL)')
    anh_bia = models.ImageField(upload_to='cms/anh_bia/%Y/%m/', blank=True, null=True, verbose_name='Ảnh bìa (tải lên)')
    category = models.ForeignKey(
        DanhMuc,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='cac_bai_viet',
        verbose_name='Danh mục',
    )
    summary = models.TextField(blank=True, verbose_name='Tóm tắt')
    is_published = models.BooleanField(default=True, verbose_name='Xuất bản')
    noi_bat = models.BooleanField(default=False, verbose_name='Ghim nổi bật')
    ngay_dang = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name='Ngày đăng (đặt ngày tương lai để hẹn giờ)')
    thu_tu = models.IntegerField(default=0, verbose_name='Thứ tự')
    # Người đăng / sửa: tài khoản lấy từ token, tên hiển thị do Gateway gửi kèm
    nguoi_dang = models.CharField(max_length=150, blank=True, default='', verbose_name='Tài khoản người đăng')
    ten_nguoi_dang = models.CharField(max_length=200, blank=True, default='', verbose_name='Người đăng')
    don_vi_nguoi_dang = models.CharField(max_length=200, blank=True, default='', verbose_name='Đơn vị người đăng')
    nguoi_sua = models.CharField(max_length=150, blank=True, default='', verbose_name='Tài khoản sửa lần cuối')
    ten_nguoi_sua = models.CharField(max_length=200, blank=True, default='', verbose_name='Người sửa lần cuối')
    luot_xem = models.PositiveIntegerField(default=0, verbose_name='Lượt xem')
    luot_chia_se = models.PositiveIntegerField(default=0, verbose_name='Lượt chia sẻ')
    chuoi_tim_kiem = models.TextField(blank=True, default='', editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-noi_bat', '-ngay_dang', '-created_at']

    def __str__(self):
        return self.tieu_de

    @property
    def trang_thai(self):
        from django.utils import timezone
        if not self.is_published:
            return 'NHAP'
        if self.ngay_dang and self.ngay_dang > timezone.now():
            return 'HEN_GIO'
        return 'DA_DANG'

    def save(self, *args, **kwargs):
        from django.utils import timezone
        if self.noi_dung:
            self.noi_dung = sanitize_html(self.noi_dung)
        if not self.slug:
            self.slug = tao_slug(self.tieu_de, BaiViet, self.pk)
        if not self.ngay_dang:
            self.ngay_dang = timezone.now()
        from .utils import chuoi_tim_kiem
        self.chuoi_tim_kiem = chuoi_tim_kiem(self.tieu_de, self.summary, self.noi_dung)
        super().save(*args, **kwargs)


def _ten_an_toan(name):
    import os
    import re
    base, ext = os.path.splitext(os.path.basename(name or 'tep'))
    base = re.sub(r'[^\w.\-]+', '_', slugify(base.replace('đ', 'd').replace('Đ', 'D')) or 'tep')[:80]
    return f'{base}{ext.lower()[:10]}'


def _duong_dan_tep(instance, filename):
    from django.utils import timezone
    import uuid
    d = timezone.now()
    return f'cms/tep/{d:%Y/%m}/{uuid.uuid4().hex[:8]}_{_ten_an_toan(filename)}'


def _duong_dan_anh(instance, filename):
    from django.utils import timezone
    import uuid
    d = timezone.now()
    return f'cms/anh/{d:%Y/%m}/{uuid.uuid4().hex[:8]}_{_ten_an_toan(filename)}'


class TepDinhKem(models.Model):
    """Tệp đính kèm (nhiều tệp) cho bài viết hoặc văn bản quy chế."""
    bai_viet = models.ForeignKey(BaiViet, on_delete=models.CASCADE, null=True, blank=True, related_name='tep_dinh_kem')
    van_ban = models.ForeignKey('VanBanQuyChe', on_delete=models.CASCADE, null=True, blank=True, related_name='tep_dinh_kem')
    file = models.FileField(upload_to=_duong_dan_tep, max_length=300)
    ten_goc = models.CharField(max_length=255, verbose_name='Tên tệp')
    kich_thuoc = models.PositiveBigIntegerField(default=0, verbose_name='Dung lượng (byte)')
    loai = models.CharField(max_length=120, blank=True, default='', verbose_name='Kiểu tệp')
    hien_thi_pdf = models.BooleanField(default=True, verbose_name='Hiển thị nội dung PDF trong bài')
    thu_tu = models.IntegerField(default=0)
    luot_tai = models.PositiveIntegerField(default=0, verbose_name='Lượt tải')
    nguoi_tai_len = models.CharField(max_length=150, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['thu_tu', 'id']

    def __str__(self):
        return self.ten_goc

    @property
    def la_pdf(self):
        return (self.ten_goc or '').lower().endswith('.pdf')


class AnhTaiLen(models.Model):
    """Ảnh tải lên từ trình soạn thảo (chèn vào nội dung bài viết, văn bản)."""
    file = models.ImageField(upload_to=_duong_dan_anh, max_length=300)
    ten_goc = models.CharField(max_length=255)
    kich_thuoc = models.PositiveBigIntegerField(default=0)
    nguoi_tai_len = models.CharField(max_length=150, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']


class ThongKeNgay(models.Model):
    """Lượt xem / chia sẻ / tải tệp của từng bài theo ngày – vẽ biểu đồ dashboard."""
    bai_viet = models.ForeignKey(BaiViet, on_delete=models.CASCADE, related_name='thong_ke_ngay')
    ngay = models.DateField(db_index=True)
    luot_xem = models.PositiveIntegerField(default=0)
    luot_chia_se = models.PositiveIntegerField(default=0)
    luot_tai = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('bai_viet', 'ngay')


class LuotChiaSe(models.Model):
    KENH = [('facebook', 'Facebook'), ('zalo', 'Zalo'), ('he_thong', 'Chia sẻ của điện thoại'),
            ('sao_chep', 'Sao chép liên kết'), ('email', 'Email'), ('khac', 'Khác')]
    bai_viet = models.ForeignKey(BaiViet, on_delete=models.CASCADE, related_name='luot_chia_se_ds')
    kenh = models.CharField(max_length=20, choices=KENH, default='khac')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


# ============================================
# SLIDER
# ============================================
class Slider(models.Model):
    """Ảnh banner đầu trang chủ sinh viên (kiểu humg.edu.vn): ảnh tràn ngang 4:1, chữ đặt bên trái."""
    tieu_de = models.CharField('Tiêu đề lớn', max_length=100)
    # URL tuyệt đối hoặc đường dẫn /media/... của ảnh tải lên qua Gateway (nên 1920×480, tỉ lệ 4:1)
    hinh_anh = models.CharField(max_length=300, blank=True, default='')
    duong_dan = models.CharField(max_length=200, blank=True)
    dong_tren = models.CharField('Dòng nhỏ phía trên tiêu đề', max_length=80, blank=True, default='')
    dong_duoi = models.CharField('Dòng nổi bật dưới tiêu đề', max_length=120, blank=True, default='')
    mo_ta = models.CharField('Mô tả ngắn', max_length=200, blank=True, default='')
    nhan = models.CharField('Nhãn (cách nhau bởi dấu phẩy)', max_length=200, blank=True, default='')
    nut_chinh = models.CharField('Chữ trên nút chính (mở Đường dẫn)', max_length=40, blank=True, default='')
    nut_phu = models.CharField('Chữ trên nút phụ', max_length=40, blank=True, default='')
    duong_dan_phu = models.CharField('Đường dẫn nút phụ', max_length=200, blank=True, default='')
    hien_chu = models.BooleanField('Hiện chữ trên ảnh', default=True,
                                   help_text='Tắt khi ảnh đã có sẵn chữ: cả ảnh bấm được, mở Đường dẫn.')
    thu_tu = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True, verbose_name='Kích hoạt')

    class Meta:
        ordering = ['thu_tu', 'id']

    def __str__(self):
        return self.tieu_de


# ============================================
# QUICKLINK
# ============================================
class QuickLink(models.Model):
    ten = models.CharField(max_length=100)
    duong_dan = models.CharField(max_length=200)
    thu_tu = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True, verbose_name='Kích hoạt')

    class Meta:
        ordering = ['thu_tu', 'id']

    def __str__(self):
        return self.ten


# ============================================
# VĂN BẢN QUY CHẾ
# ============================================
class VanBanQuyChe(models.Model):
    LOAI_CHOICES = [
        ('QUY_CHE', 'Quy chế'),
        ('BIEU_MAU', 'Biểu mẫu'),
        ('HUONG_DAN', 'Hướng dẫn'),
        ('VAN_BAN', 'Văn bản khác'),
    ]

    tieu_de = models.CharField(max_length=200, verbose_name='Tiêu đề')
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    loai = models.CharField(max_length=20, choices=LOAI_CHOICES, default='QUY_CHE')
    noi_dung = models.TextField(blank=True, default='')
    file_dinh_kem = models.FileField(upload_to='van_ban/', blank=True, null=True)
    so_hieu = models.CharField(max_length=100, blank=True, default='', verbose_name='Số hiệu văn bản')
    ngay_ban_hanh = models.DateField(null=True, blank=True, verbose_name='Ngày ban hành')
    thu_tu = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    nguoi_dang = models.CharField(max_length=150, blank=True, default='')
    ten_nguoi_dang = models.CharField(max_length=200, blank=True, default='', verbose_name='Người đăng')
    luot_xem = models.PositiveIntegerField(default=0, verbose_name='Lượt xem')
    chuoi_tim_kiem = models.TextField(blank=True, default='', editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['thu_tu', '-created_at']

    def __str__(self):
        return self.tieu_de

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = tao_slug(self.tieu_de, VanBanQuyChe, self.pk)
        if self.noi_dung:
            self.noi_dung = sanitize_html(self.noi_dung)
        from .utils import chuoi_tim_kiem
        self.chuoi_tim_kiem = chuoi_tim_kiem(self.so_hieu, self.tieu_de, self.noi_dung)
        super().save(*args, **kwargs)


# Xoá tệp trên đĩa khi xoá bản ghi (kể cả khi xoá bài viết kéo theo tệp) – tránh tệp mồ côi
from django.db.models.signals import post_delete, pre_save  # noqa: E402
from django.dispatch import receiver  # noqa: E402


def _xoa_file(f):
    try:
        if f and f.name and f.storage.exists(f.name):
            f.storage.delete(f.name)
    except Exception:
        pass


@receiver(post_delete, sender=TepDinhKem)
@receiver(post_delete, sender=AnhTaiLen)
def _xoa_tep(sender, instance, **kwargs):
    _xoa_file(instance.file)


@receiver(post_delete, sender=BaiViet)
def _xoa_anh_bia(sender, instance, **kwargs):
    _xoa_file(instance.anh_bia)


@receiver(post_delete, sender=VanBanQuyChe)
def _xoa_file_van_ban(sender, instance, **kwargs):
    _xoa_file(instance.file_dinh_kem)


@receiver(pre_save, sender=BaiViet)
def _xoa_anh_bia_cu(sender, instance, **kwargs):
    """Đổi ảnh bìa thì xoá ảnh cũ."""
    if not instance.pk:
        return
    cu = BaiViet.objects.filter(pk=instance.pk).values_list('anh_bia', flat=True).first()
    if cu and cu != (instance.anh_bia.name if instance.anh_bia else ''):
        from django.core.files.storage import default_storage
        try:
            if default_storage.exists(cu):
                default_storage.delete(cu)
        except Exception:
            pass