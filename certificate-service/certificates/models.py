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