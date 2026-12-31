from django.db import models


class DanhMucChungChi(models.Model):
    LOAI_CHOICES = [
        ('NGOAI_NGU', 'Ngoại ngữ'),      # ✅ Đổi từ 'NN'
        ('TIN_HOC',   'Tin học'),         # ✅ Đổi từ 'TH'
    ]

    NGON_NGU_CHOICES = [('', '—'), ('Anh', 'Tiếng Anh'), ('Trung', 'Tiếng Trung'), ('Nhat', 'Tiếng Nhật'),
                        ('Han', 'Tiếng Hàn'), ('Khac', 'Ngoại ngữ khác')]

    ma_danh_muc = models.CharField(max_length=20, unique=True)
    ten_danh_muc = models.CharField(max_length=200)
    loai = models.CharField(max_length=20, choices=LOAI_CHOICES)
    bac = models.IntegerField(default=1)
    # --- theo QĐ 1164/2021, 2323/2025, 1763/2026
    nhom = models.CharField('Nhóm chứng chỉ', max_length=30, blank=True, default='',
                            help_text='IELTS, TOEIC, TOEFL_ITP, TOEFL_IBT, ... – dùng so ngưỡng điểm (vd chương trình tiên tiến)')
    ngon_ngu = models.CharField('Ngôn ngữ', max_length=10, choices=NGON_NGU_CHOICES, blank=True, default='')
    nguong = models.CharField('Mức điểm / điều kiện', max_length=120, blank=True, default='')
    cong_nhan_tu = models.DateField('Công nhận cho chứng chỉ cấp từ ngày', null=True, blank=True)
    khoa_tu = models.PositiveSmallIntegerField('Áp dụng từ khóa', null=True, blank=True)
    khoa_den = models.PositiveSmallIntegerField('Áp dụng đến khóa', null=True, blank=True)
    vo_thoi_han = models.BooleanField('Văn bằng – không hết hạn', default=False)
    can_cu = models.CharField('Căn cứ', max_length=120, blank=True, default='')
    dung_cho_tien_tien = models.BooleanField(
        'Dùng cho CT tiên tiến', default=False,
        help_text='Thuộc danh sách chứng chỉ "tương đương" của chương trình tiên tiến (phải đạt bậc 4).')
    is_active = models.BooleanField('Đang công nhận', default=True)
    thu_tu = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['loai', 'thu_tu', 'id']

    def __str__(self):
        return self.ten_danh_muc


class ChungChi(models.Model):
    TRANG_THAI_CHOICES = [
        ('DAT',      'Đạt / Hợp lệ'),      # ✅ Thêm mới
        ('CHUA_DAT', 'Chưa đạt'),
        ('CHO',      'Chờ duyệt'),         # ✅ Thêm mới
        ('TU_CHOI',  'Từ chối'),           # ✅ Thêm mới
        ('HET_HAN',  'Hết hạn'),
        ('THU_HOI',  'Thu hồi'),
    ]

    sinh_vien_id = models.IntegerField(db_index=True)          # ✅ Thêm index
    danh_muc = models.ForeignKey(
        DanhMucChungChi,
        on_delete=models.PROTECT,                              # ✅ Đổi từ CASCADE
        related_name='cac_chung_chi',                          # ✅ Thêm related_name
    )
    so_chung_chi = models.CharField(max_length=50, unique=True)
    ngay_cap = models.DateField()
    ngay_het_han = models.DateField(null=True, blank=True)
    diem_so = models.FloatField(null=True, blank=True)
    hinh_thuc_thi = models.CharField(max_length=50, blank=True)
    trang_thai = models.CharField(
        max_length=20,
        choices=TRANG_THAI_CHOICES,
        default='CHO',                                         # ✅ Đổi default
    )
    da_xet_duyet = models.BooleanField(default=False)
    file_minh_chung = models.FileField('Ảnh / bản scan chứng chỉ', upload_to='chung_chi/%Y/%m/', blank=True, null=True)
    ngay_nop = models.DateTimeField(auto_now_add=True, null=True)
    ghi_chu_xac_minh = models.TextField('Ghi chú duyệt / lý do từ chối', blank=True, default='')
    # QĐ 1763/QĐ-MĐC Điều 8: chứng chỉ phải được xác thực trước khi dùng làm căn cứ
    XAC_THUC_CHOICES = [
        ('', 'Chưa xác thực'),
        ('TRA_CUU', 'Tra cứu cơ sở dữ liệu / cổng thông tin của tổ chức cấp'),
        ('MA_QR', 'Kiểm tra mã xác thực, mã QR, chữ ký số'),
        ('CSDL_NN', 'Đối chiếu cơ sở dữ liệu của cơ quan nhà nước'),
        ('VAN_BAN', 'Xác nhận bằng văn bản của tổ chức cấp'),
        ('DOI_CHIEU', 'Đối chiếu bản gốc (duyệt trước QĐ 1763)'),
    ]
    hinh_thuc_xac_thuc = models.CharField(max_length=20, choices=XAC_THUC_CHOICES, blank=True, default='')
    ma_tra_cuu = models.CharField('Mã / đường dẫn tra cứu', max_length=300, blank=True, default='')
    nguoi_xac_thuc = models.CharField(max_length=150, blank=True, default='')
    ngay_xac_thuc = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-ngay_cap']

    def __str__(self):
        return f"{self.so_chung_chi} - SV {self.sinh_vien_id}"

# ====================================================================== ĐĂNG KÝ NHẬN CHỨNG NHẬN CĐR
HUONG_DAN_CHUNG_NHAN = (
    'Đăng ký từ ngày 1 đến hết tháng: Trung tâm làm chứng nhận và trả vào tuần đầu tiên của tháng sau. '
    'Thông báo nhận chứng nhận đăng trên website và fanpage của Trung tâm.\n'
    'Nhờ người nhận hộ: người nhận mang giấy ủy quyền theo mẫu của Trung tâm.')


class CauHinhChungNhan(models.Model):
    """Một bản ghi duy nhất (pk=1): mở / đóng nhận đăng ký trên Cổng và lời hướng dẫn cho sinh viên."""
    mo_dang_ky = models.BooleanField('Mở đăng ký trên Cổng', default=True)
    huong_dan = models.TextField('Hướng dẫn cho sinh viên', blank=True, default=HUONG_DAN_CHUNG_NHAN)
    link_uy_quyen = models.URLField('Đường dẫn mẫu giấy ủy quyền', max_length=500, blank=True, default='')
    cau_hoi = models.JSONField('Câu hỏi bổ sung trên form đăng ký', default=list, blank=True,
                               help_text='Câu hỏi riêng theo đợt (tháng) – xem certificates/cau_hoi.py')
    nguoi_cap_nhat = models.CharField(max_length=150, blank=True, default='')
    cap_nhat_luc = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Cấu hình đăng ký chứng nhận'

    @classmethod
    def lay(cls):
        return cls.objects.get_or_create(pk=1)[0]


class DangKyChungNhan(models.Model):
    """Sinh viên đã đạt CĐR đăng ký nhận chứng nhận Tin học / Ngoại ngữ (thay form đăng ký rời).
    Mỗi bản ghi một loại; đăng ký cả hai -> hai bản ghi để theo dõi riêng."""

    class Loai(models.TextChoices):
        TIN_HOC = 'TIN_HOC', 'Tin học'
        NGOAI_NGU = 'NGOAI_NGU', 'Ngoại ngữ'

    class TrangThai(models.TextChoices):
        CHO_XU_LY = 'CHO_XU_LY', 'Chờ xử lý'
        DANG_LAM = 'DANG_LAM', 'Đang làm chứng nhận'
        DA_CO = 'DA_CO', 'Đã có – mời nhận'
        DA_NHAN = 'DA_NHAN', 'Đã nhận'
        TU_CHOI = 'TU_CHOI', 'Không đủ điều kiện'
        HUY = 'HUY', 'Đã hủy'

    CON_HIEU_LUC = ('CHO_XU_LY', 'DANG_LAM', 'DA_CO', 'DA_NHAN')

    loai = models.CharField(max_length=10, choices=Loai.choices)
    sinh_vien_id = models.IntegerField(null=True, blank=True, db_index=True)
    ma_sv = models.CharField('MSSV', max_length=20, db_index=True)
    ho_ten = models.CharField(max_length=150)
    ngay_sinh = models.DateField(null=True, blank=True)
    lop = models.CharField(max_length=50, blank=True, default='')
    khoa = models.CharField('Khóa', max_length=20, blank=True, default='')
    sdt = models.CharField(max_length=20, blank=True, default='')
    email = models.CharField(max_length=150, blank=True, default='')
    ky = models.CharField('Tháng đăng ký (YYYY-MM)', max_length=7, db_index=True)
    can_cu = models.CharField('Căn cứ đạt CĐR khi đăng ký', max_length=300, blank=True, default='')
    ghi_chu = models.CharField('Ghi chú của sinh viên', max_length=255, blank=True, default='')
    tra_loi = models.JSONField('Câu trả lời câu hỏi bổ sung', default=list, blank=True)
    trang_thai = models.CharField(max_length=12, choices=TrangThai.choices, default=TrangThai.CHO_XU_LY, db_index=True)
    ly_do = models.CharField('Ghi chú của cán bộ / lý do', max_length=255, blank=True, default='')
    nguoi_nhan_ho = models.CharField('Người nhận hộ (ủy quyền)', max_length=150, blank=True, default='')
    nguoi_tao = models.CharField('Cán bộ nhập hộ', max_length=150, blank=True, default='')
    nguoi_xu_ly = models.CharField(max_length=150, blank=True, default='')
    ngay_dang_ky = models.DateTimeField(auto_now_add=True)
    ngay_cap_nhat = models.DateTimeField(auto_now=True)
    ngay_nhan = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-ngay_dang_ky', '-id']
        constraints = [models.UniqueConstraint(
            fields=['ma_sv', 'loai'], condition=models.Q(trang_thai__in=('CHO_XU_LY', 'DANG_LAM', 'DA_CO', 'DA_NHAN')),
            name='cn_mot_dang_ky_hieu_luc_moi_loai')]

    @property
    def ma_dang_ky(self):
        return f'CN{self.pk:05d}' if self.pk else ''

    def __str__(self):
        return f'{self.ma_dang_ky} {self.ma_sv} {self.loai}'
