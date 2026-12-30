from django.db import models


class Khoa(models.Model):
    ma_khoa = models.CharField(max_length=20, unique=True)
    ten_khoa = models.CharField(max_length=200)

    def __str__(self):
        return self.ten_khoa

class NganhDaoTao(models.Model):
    ma_nganh = models.CharField(max_length=30, blank=True, null=True)
    ten_nganh = models.CharField(max_length=255)
    khoa = models.ForeignKey(Khoa, on_delete=models.SET_NULL, null=True, blank=True, related_name='cac_nganh')
    loai_nganh = models.CharField(max_length=30, choices=[('THUONG', 'Ngành thông thường'), ('NGON_NGU_ANH', 'Ngôn ngữ Anh'), ('NGON_NGU_TRUNG', 'Ngôn ngữ Trung Quốc')], default='THUONG')
    thoi_gian_dao_tao_nam = models.FloatField(default=4.0)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.ten_nganh

class KhoaHoc(models.Model):
    """Danh mục khóa học (khóa tuyển sinh): K68 = nhập học 2023. MSSV HUMG mở đầu bằng 2 số cuối năm nhập học.
    Dùng để gán khóa khi nhập sinh viên, lọc báo cáo theo khóa và chọn đối tượng đăng ký thi / học."""
    ma = models.CharField('Mã khóa', max_length=10, unique=True)                   # K68
    nam_nhap_hoc = models.PositiveSmallIntegerField('Năm nhập học', unique=True)   # 2023
    nam_tot_nghiep_du_kien = models.PositiveSmallIntegerField('Năm tốt nghiệp dự kiến', null=True, blank=True)
    ghi_chu = models.CharField('Ghi chú', max_length=255, blank=True, default='')
    is_active = models.BooleanField('Đang đào tạo', default=True)

    class Meta:
        ordering = ['-nam_nhap_hoc']
        verbose_name = 'Khóa học'

    def __str__(self):
        return self.ma

    @property
    def tien_to_mssv(self):
        return f'{self.nam_nhap_hoc % 100:02d}'


class HocKy(models.Model):
    """Danh mục học kỳ theo năm học. Đợt đăng ký lớp, đợt xét CĐR... chọn học kỳ từ danh mục này."""
    LOAI_CHOICES = [('HK1', 'Học kỳ 1'), ('HK2', 'Học kỳ 2'), ('HE', 'Học kỳ hè')]
    nam_hoc = models.CharField('Năm học', max_length=9)                  # 2026-2027
    loai = models.CharField('Học kỳ', max_length=3, choices=LOAI_CHOICES)
    ngay_bat_dau = models.DateField('Ngày bắt đầu', null=True, blank=True)
    ngay_ket_thuc = models.DateField('Ngày kết thúc', null=True, blank=True)
    ghi_chu = models.CharField('Ghi chú', max_length=255, blank=True, default='')

    class Meta:
        ordering = ['-nam_hoc', 'loai']
        verbose_name = 'Học kỳ'
        constraints = [models.UniqueConstraint(fields=['nam_hoc', 'loai'], name='hoc_ky_unique')]

    def __str__(self):
        return self.ten

    @property
    def ten(self):
        return f'{self.get_loai_display()} năm học {self.nam_hoc}'


CHUONG_TRINH_CHOICES = [
    ('DAI_TRA', 'Đại trà'),
    ('CLC', 'Chất lượng cao'),
    ('TIEN_TIEN', 'Tiên tiến'),
]
HE_DAO_TAO_CHOICES = [
    ('CHINH_QUY', 'Chính quy'),
    ('VLVH', 'Vừa làm vừa học'),
    ('VB2', 'Văn bằng 2'),
    ('LIEN_THONG', 'Liên thông'),
]
LOAI_NGANH_CHOICES = [('THUONG', 'Ngành thông thường'), ('NGON_NGU_ANH', 'Ngôn ngữ Anh'), ('NGON_NGU_TRUNG', 'Ngôn ngữ Trung Quốc')]


class SinhVien(models.Model):
    ma_sv = models.CharField(max_length=20, unique=True)
    ho_ten = models.CharField(max_length=100)
    ngay_sinh = models.DateField(null=True, blank=True)
    gioi_tinh = models.CharField(max_length=10, choices=[('Nam','Nam'),('Nữ','Nữ')], blank=True)
    email_truong = models.EmailField(unique=True, null=True, blank=True, verbose_name="Email trường")
    email_ca_nhan = models.EmailField(blank=True, null=True, verbose_name="Email cá nhân")
    anh_dai_dien = models.ImageField(upload_to='avatars/', blank=True, null=True, verbose_name="Ảnh đại diện")
    so_dien_thoai = models.CharField(max_length=15, blank=True)
    khoa = models.ForeignKey(Khoa, on_delete=models.SET_NULL, null=True)
    nganh = models.ForeignKey(NganhDaoTao, on_delete=models.SET_NULL, null=True)
    khoa_hoc = models.CharField(max_length=10)
    nam_nhap_hoc = models.IntegerField()
    lop = models.CharField(max_length=50, blank=True, null=True)
    chuong_trinh = models.CharField('Chương trình', max_length=20, choices=CHUONG_TRINH_CHOICES, default='DAI_TRA')
    he_dao_tao = models.CharField('Hệ đào tạo', max_length=20, choices=HE_DAO_TAO_CHOICES, default='CHINH_QUY')
    # Miễn chuẩn đầu ra (QĐ 2323: bằng ĐH/CĐ ngôn ngữ Anh, SV nước ngoài, văn bằng 2 có minh chứng…)
    da_mien_cdr = models.BooleanField('Miễn cả hai chuẩn', default=False)
    mien_ngoai_ngu = models.BooleanField('Miễn CĐR ngoại ngữ', default=False)
    mien_tin_hoc = models.BooleanField('Miễn CĐR CNTT', default=False)
    ly_do_mien = models.CharField('Lý do miễn', max_length=255, blank=True, default='')
    so_qd_mien = models.CharField('Số quyết định miễn', max_length=100, blank=True, default='')
    du_lieu_mau = models.BooleanField('Dữ liệu mẫu (thử nghiệm)', default=False, db_index=True)
    xac_minh = models.BooleanField('Hồ sơ đã xác minh', default=True,
                                   help_text='Hồ sơ tạo tự động khi đăng nhập bằng email trường là chưa xác minh')

    def __str__(self):
        return f"{self.ma_sv} - {self.ho_ten}"

    # ---- Chuẩn đầu ra: tính bằng students.cdr_engine (một nguồn duy nhất cho mọi màn hình, báo cáo)
    def cdr_status(self):
        from .cdr_engine import evaluate_one
        return evaluate_one(self)

    @property
    def check_dat_ngoai_ngu(self):
        return self.cdr_status()['dat_nn']

    @property
    def check_dat_tin_hoc(self):
        return self.cdr_status()['dat_th']

    @property
    def dat_chuan_dau_ra(self):
        return self.cdr_status()['dat_chuan_dau_ra']

    def get_required_foreign_language_level(self):
        from .cdr_engine import chon_tieu_chi
        return chon_tieu_chi(self)['bac_ngoai_ngu']


class TieuChiCDR(models.Model):
    """Tiêu chí chuẩn đầu ra theo đối tượng (chương trình / loại ngành / ngành / khóa). Admin cấu hình."""
    ten = models.CharField('Tên tiêu chí', max_length=200)
    chuong_trinh = models.CharField('Chương trình', max_length=20, choices=CHUONG_TRINH_CHOICES, blank=True, default='')
    loai_nganh = models.CharField('Loại ngành', max_length=30, choices=LOAI_NGANH_CHOICES, blank=True, default='')
    nganh = models.ForeignKey(NganhDaoTao, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Ngành')
    khoa_tu = models.PositiveSmallIntegerField('Áp dụng từ khóa', null=True, blank=True)
    khoa_den = models.PositiveSmallIntegerField('Đến khóa', null=True, blank=True)
    bac_ngoai_ngu = models.PositiveSmallIntegerField('Bậc ngoại ngữ yêu cầu (KNLNN 6 bậc)', default=3)
    bac_ngoai_ngu_moc_dakl = models.PositiveSmallIntegerField(
        'Bậc ngoại ngữ tại mốc nhận ĐA/KL', null=True, blank=True,
        help_text='Để trống = như bậc yêu cầu. CLC: bậc 3 khi nhận ĐA/KL, bậc 4 khi công nhận tốt nghiệp.')
    tinh_ky_thi_trung_tam = models.BooleanField(
        'Tính kỳ kiểm tra CĐR ngoại ngữ của Trung tâm', default=True,
        help_text='Tắt cho CT tiên tiến: chỉ nhận chứng chỉ trong danh sách tương đương.')
    chi_chung_chi_tien_tien = models.BooleanField(
        'Chỉ nhận chứng chỉ NN đánh dấu "Dùng cho CT tiên tiến"', default=False)
    yeu_cau_tin_hoc = models.BooleanField('Yêu cầu chuẩn CNTT', default=True)
    hieu_luc_thang = models.PositiveSmallIntegerField('Hiệu lực kết quả / chứng chỉ (tháng)', default=60)
    ngon_ngu_yeu_cau = models.CharField('Ngoại ngữ bắt buộc', max_length=10, blank=True, default='',
                                        help_text="'' = mọi ngoại ngữ; 'Anh' / 'Trung' cho ngành Ngôn ngữ Anh / Trung Quốc")
    nguong_chung_chi = models.JSONField('Ngưỡng điểm theo loại chứng chỉ', default=dict, blank=True,
                                        help_text='vd {"IELTS": 5.5, "TOEIC": 660, "TOEFL_ITP": 550, "TOEFL_IBT": 65}')
    ghi_chu = models.TextField('Ghi chú', blank=True, default='')
    is_active = models.BooleanField('Đang áp dụng', default=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.ten


class CauHinhCanhBao(models.Model):
    """Tiêu chí 'nguy cơ chậm tiến độ' và cấu hình gửi cảnh báo (chỉ một bản ghi)."""
    nam_thu_canh_bao = models.PositiveSmallIntegerField('Từ năm thứ (chưa thi lần nào)', default=3)
    so_lan_truot = models.PositiveSmallIntegerField('Số lần trượt', default=2)
    thang_sap_het_han = models.PositiveSmallIntegerField('Sắp hết hạn trong (tháng)', default=6)
    canh_bao_nam_cuoi = models.BooleanField('Cảnh báo năm cuối chưa đạt', default=True)
    tu_dong_gui = models.BooleanField('Tự động gửi email cảnh báo', default=False)
    chu_ky_ngay = models.PositiveSmallIntegerField('Không gửi lại trong (ngày)', default=7)
    tieu_de_email = models.CharField('Tiêu đề email', max_length=200,
                                     default='[CFI HUMG] Nhắc hoàn thành chuẩn đầu ra ngoại ngữ, CNTT')
    noi_dung_email = models.TextField('Nội dung email', default=(
        'Chào {ho_ten} ({ma_sv}),\n\n'
        'Trung tâm Ngoại ngữ - Tin học HUMG nhắc bạn về tình trạng chuẩn đầu ra:\n{ly_do}\n\n'
        'Sinh viên phải đạt chuẩn đầu ra trước khi nhận Đồ án/Khóa luận tốt nghiệp. '
        'Xem lịch thi, đăng ký lớp bồi dưỡng hoặc nộp chứng chỉ tại cổng sinh viên.\n\n'
        'Trân trọng,\nTrung tâm Ngoại ngữ - Tin học HUMG'))
    cap_nhat_luc = models.DateTimeField(auto_now=True)

    @classmethod
    def get(cls):
        obj = cls.objects.order_by('id').first()
        return obj or cls.objects.create()


MOC_CHOICES = [('DA_KL', 'Xét nhận đồ án / khóa luận'), ('TOT_NGHIEP', 'Xét công nhận tốt nghiệp')]


class DotXetCDR(models.Model):
    """Đợt rà soát CĐR do Phòng Đào tạo thông báo (giao ĐA/KL hoặc xét tốt nghiệp). Chốt = lưu bản chụp, chỉ xem."""
    DANG_MO, DA_CHOT = 'DANG_MO', 'DA_CHOT'
    TRANG_THAI_CHOICES = [(DANG_MO, 'Đang rà soát'), (DA_CHOT, 'Đã chốt')]

    MON_CHOICES = [('NN', 'CĐR Ngoại ngữ'), ('TH', 'CĐR Tin học')]

    ten = models.CharField('Tên đợt', max_length=200)
    mon = models.CharField('Chuẩn xét', max_length=2, choices=MON_CHOICES, blank=True, default='',
                           help_text='CĐR Ngoại ngữ và CĐR Tin học lập, chốt, gửi riêng. Để trống: đợt cũ (trước khi tách)')
    loai_moc = models.CharField('Mốc xét', max_length=20, choices=MOC_CHOICES)
    ngay_xet = models.DateField('Ngày xét (tính hiệu lực kết quả, chứng chỉ)')
    khoa_hoc = models.CharField('Khóa', max_length=100, blank=True, default='',
                                help_text='vd "K69" hoặc "K69, K70"; để trống = mọi khóa')
    khoa = models.ForeignKey(Khoa, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Khoa')
    nganh = models.ForeignKey(NganhDaoTao, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Ngành')
    chuong_trinh = models.CharField('Chương trình', max_length=20, choices=CHUONG_TRINH_CHOICES, blank=True, default='')
    lop = models.CharField('Lớp', max_length=50, blank=True, default='')
    can_cu = models.CharField('Căn cứ (thông báo của Phòng Đào tạo)', max_length=255, blank=True, default='')
    ghi_chu = models.TextField('Ghi chú', blank=True, default='')
    trang_thai = models.CharField(max_length=10, choices=TRANG_THAI_CHOICES, default=DANG_MO)
    nguoi_tao = models.CharField(max_length=150, blank=True, default='')
    tao_luc = models.DateTimeField(auto_now_add=True)
    nguoi_chot = models.CharField(max_length=150, blank=True, default='')
    chot_luc = models.DateTimeField(null=True, blank=True)
    so_sv = models.PositiveIntegerField(default=0)
    so_dat = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-ngay_xet', '-id']

    def __str__(self):
        return self.ten

    def danh_sach_khoa(self):
        import re
        return [f'K{n}' for n in re.findall(r'\d+', self.khoa_hoc or '')]


class KetQuaXetCDR(models.Model):
    """Bản chụp kết quả rà soát của một sinh viên tại thời điểm chốt đợt (không tính lại)."""
    dot = models.ForeignKey(DotXetCDR, on_delete=models.CASCADE, related_name='ket_qua')
    sinh_vien = models.ForeignKey(SinhVien, on_delete=models.SET_NULL, null=True, related_name='ket_qua_xet_cdr')
    ma_sv = models.CharField(max_length=20)
    ho_ten = models.CharField(max_length=100, blank=True, default='')
    lop = models.CharField(max_length=50, blank=True, default='')
    khoa_id = models.IntegerField(null=True, blank=True)
    dat_nn = models.BooleanField(default=False)
    dat_th = models.BooleanField(default=False)
    dat_cdr = models.BooleanField(default=False)
    du_lieu = models.JSONField(default=dict)

    class Meta:
        ordering = ['lop', 'ma_sv']
        constraints = [models.UniqueConstraint(fields=['dot', 'ma_sv'], name='uniq_ket_qua_dot_ma_sv')]


class LichSuDotXet(models.Model):
    """Nhật ký đợt xét: tạo, sửa, chốt, mở khóa (mở khóa bắt buộc lý do + người duyệt)."""
    HANH_DONG = [('TAO', 'Tạo đợt'), ('SUA', 'Sửa thông tin'), ('CHOT', 'Chốt danh sách'), ('MO_KHOA', 'Mở khóa')]
    dot = models.ForeignKey(DotXetCDR, on_delete=models.CASCADE, related_name='lich_su')
    hanh_dong = models.CharField(max_length=10, choices=HANH_DONG)
    nguoi = models.CharField(max_length=150, blank=True, default='')
    vai_tro = models.CharField(max_length=20, blank=True, default='')
    luc = models.DateTimeField(auto_now_add=True)
    ly_do = models.TextField(blank=True, default='')
    nguoi_duyet = models.CharField(max_length=150, blank=True, default='')
    so_sv = models.PositiveIntegerField(null=True, blank=True)
    so_dat = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['-luc', '-id']


class GhiChuTuVan(models.Model):
    """Ý kiến tư vấn của cố vấn học tập / cán bộ cho sinh viên."""
    sinh_vien = models.ForeignKey(SinhVien, on_delete=models.CASCADE, related_name='ghi_chu_tu_van')
    noi_dung = models.TextField()
    nguoi_tao = models.CharField(max_length=150)
    vai_tro = models.CharField(max_length=20, blank=True, default='')
    sinh_vien_xem_duoc = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
