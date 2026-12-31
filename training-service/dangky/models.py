"""Đăng ký lớp theo đợt (TATC / TĐNN) và đăng ký lớp bồi dưỡng chuẩn đầu ra.

Ghép từ ứng dụng "Đăng ký lớp TATC 2027" (bản V15):
- Mỗi đợt có danh sách sinh viên được đăng ký (whitelist) và bộ Nhóm / TKB riêng.
- Đợt cũ (mode_based = False): danh sách có sẵn nhóm ban đầu, sĩ số là kế hoạch (chỉ cảnh báo vượt).
- Đợt phân hình thức (mode_based = True): sinh viên chọn nhóm cùng hình thức học (trực tiếp / trực tuyến),
  sĩ số là giới hạn cứng.
- Mỗi sinh viên chỉ thuộc một Nhóm trong một đợt (Registration OneToOne với CampaignStudent).
- Sinh viên đăng nhập cổng thông tin; Gateway đối chiếu MSSV (tên đăng nhập) với danh sách của đợt.

Lớp bồi dưỡng CĐR (CĐR Tin học, CĐR Ngoại ngữ):
- Sinh viên đăng ký trên Cổng (DangKyBoiDuong), Trung tâm đối soát học phí ngoài phần mềm rồi tải file lên.
- Đủ sĩ số tối thiểu (CauHinhLopBoiDuong) thì phần mềm báo cán bộ; cán bộ tạo đợt phân lớp (Campaign, loai = CDR_*)
  từ danh sách đã đối soát; sinh viên tự chọn nhóm, cán bộ xếp người chưa chọn; người chưa có lớp được bảo lưu học phí.
"""
from django.core.exceptions import ValidationError
from django.db import models

from .modes import LearningMode

LOAI_CDR = [('CDR_TH', 'CĐR Tin học'), ('CDR_NN', 'CĐR Ngoại ngữ')]
# Loại lớp của mục "Đăng ký lớp bồi dưỡng": 2 lớp bồi dưỡng CĐR và lớp TATCPlus (sinh viên chưa đủ điều kiện học
# tiếng Anh chính khóa). Học phí cả 3 loại nộp vào tài khoản của Trung tâm.
LOAI_BD = LOAI_CDR + [('TATCPLUS', 'TATCPlus')]


class Campaign(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Nháp'
        SCHEDULED = 'SCHEDULED', 'Chờ mở'
        OPEN = 'OPEN', 'Đang mở'
        CLOSED = 'CLOSED', 'Đã đóng'

    mode_based = models.BooleanField('Phân hình thức học', default=False)
    # '' = đợt TATC / TĐNN; CDR_TH / CDR_NN = đợt phân lớp bồi dưỡng chuẩn đầu ra.
    loai = models.CharField('Loại lớp', max_length=10, blank=True, default='', choices=LOAI_BD)
    name = models.CharField('Tên đợt', max_length=200)
    semester = models.CharField('Học kỳ', max_length=50, blank=True)
    academic_year = models.CharField('Năm học', max_length=50, blank=True)
    start_at = models.DateTimeField('Mở đăng ký', null=True, blank=True)
    end_at = models.DateTimeField('Đóng đăng ký', null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    phan_lop_xong = models.BooleanField('Đã kết thúc phân lớp', default=False)
    created_by = models.CharField(max_length=150, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-id']
        verbose_name = 'Đợt đăng ký'

    def __str__(self):
        return self.name


class CampaignStudent(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='students')
    student_code = models.CharField('MSSV', max_length=50)
    full_name = models.CharField('Họ và tên', max_length=255)
    date_of_birth = models.DateField('Ngày sinh', null=True, blank=True)
    learning_mode = models.CharField('Hình thức học', max_length=8, choices=LearningMode.choices, blank=True, default='')
    phone = models.CharField('SĐT', max_length=16, blank=True, default='')
    cohort = models.CharField('Khóa', max_length=50, blank=True, default='')
    tuition = models.CharField('Học phí', max_length=64, blank=True, default='')
    deferral = models.CharField('Bảo lưu', max_length=255, blank=True, default='')
    gender = models.CharField('Phái', max_length=20, blank=True)
    administrative_class = models.CharField('Mã lớp', max_length=100, blank=True)
    # Hai cột của báo cáo DanhsachTATC để xuất lại đúng cấu trúc.
    hl = models.CharField('HL', max_length=20, blank=True)
    note = models.CharField('Ghi chú', max_length=255, blank=True)
    # Đợt phân lớp CĐR: hồ sơ được tạo từ đăng ký nào.
    dang_ky = models.ForeignKey('DangKyBoiDuong', null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='ho_so_dot')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['campaign', 'student_code'], name='dk_uniq_campaign_student')]
        indexes = [models.Index(fields=['campaign', 'student_code']), models.Index(fields=['student_code'])]

    def __str__(self):
        return f'{self.student_code} - {self.full_name}'


class ClassGroup(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='groups')
    learning_mode = models.CharField('Hình thức học', max_length=8, choices=LearningMode.choices, blank=True, default='')
    group_code = models.CharField('Nhóm', max_length=50)
    subject_code = models.CharField('Mã môn', max_length=50, blank=True)
    subject_name = models.CharField('Tên môn', max_length=255, blank=True)
    capacity = models.PositiveIntegerField('Sĩ số')   # = cột "Số SV" của TKB
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['campaign', 'group_code'], name='dk_uniq_campaign_group')]
        ordering = ['group_code']

    def __str__(self):
        return f'{self.campaign} / Nhóm {self.group_code}'


class ClassSchedule(models.Model):
    group = models.ForeignKey(ClassGroup, on_delete=models.CASCADE, related_name='schedules')
    time_label = models.CharField('Khung giờ', max_length=60, blank=True, default='')
    day_of_week = models.PositiveSmallIntegerField('Thứ')          # 2..7; 8 = Chủ nhật
    start_period = models.PositiveSmallIntegerField('Tiết bắt đầu')
    number_of_periods = models.PositiveSmallIntegerField('Số tiết', default=1)
    room = models.CharField('Phòng', max_length=100, blank=True)
    start_date = models.DateField('Từ ngày', null=True, blank=True)
    end_date = models.DateField('Đến ngày', null=True, blank=True)

    class Meta:
        ordering = ['day_of_week', 'start_period']

    @property
    def end_period(self):
        return self.start_period + max(self.number_of_periods, 1) - 1

    @property
    def day_label(self):
        return 'Chủ nhật' if self.day_of_week == 8 else f'Thứ {self.day_of_week}'


class Registration(models.Model):
    student = models.OneToOneField(CampaignStudent, on_delete=models.CASCADE, related_name='registration')
    group = models.ForeignKey(ClassGroup, on_delete=models.PROTECT, related_name='registrations')
    registered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    source = models.CharField(max_length=20, default='STUDENT')    # STUDENT | IMPORT | STAFF
    changed_by = models.CharField(max_length=150, blank=True, default='')

    def clean(self):
        super().clean()
        if self.student_id and self.group_id and self.student.campaign_id != self.group.campaign_id:
            raise ValidationError('Sinh viên và nhóm lớp phải thuộc cùng một đợt đăng ký.')

    def save(self, *args, **kwargs):
        if self.student_id and self.group_id:
            if self.student.campaign_id != self.group.campaign_id:
                raise ValidationError('Không thể đăng ký sinh viên sang nhóm của đợt khác.')
            if self.group.campaign.mode_based and self.student.learning_mode != self.group.learning_mode:
                raise ValidationError('Nhóm khác hình thức học của sinh viên.')
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.student} -> {self.group}'


# =========================================================== LỚP BỒI DƯỠNG CHUẨN ĐẦU RA
class CauHinhLopBoiDuong(models.Model):
    """Một bộ cấu hình cho mỗi loại lớp (CĐR Tin học, CĐR Ngoại ngữ)."""
    loai = models.CharField('Loại lớp', max_length=10, choices=LOAI_BD, unique=True)
    mo_dang_ky = models.BooleanField('Đang mở đăng ký', default=False)
    hoc_phi = models.PositiveIntegerField('Học phí (đồng)', default=0)
    huong_dan_nop_tien = models.TextField('Hướng dẫn nộp tiền', blank=True, default='')
    si_so_toi_thieu = models.PositiveIntegerField('Sĩ số tối thiểu để mở lớp', default=20)
    si_so_toi_da = models.PositiveIntegerField('Sĩ số tối đa mỗi lớp', default=40)
    ten_mon = models.CharField('Tên lớp / môn', max_length=255, blank=True, default='')
    cho_truc_tiep = models.BooleanField('Có học trực tiếp', default=True)
    cho_truc_tuyen = models.BooleanField('Có học trực tuyến', default=True)
    mau_noi_dung = models.CharField('Cú pháp nội dung chuyển khoản', max_length=100, blank=True, default='')
    cac_dot_bao_luu = models.TextField('Các đợt được bảo lưu, không phải nộp lại (mỗi dòng một đợt)', blank=True,
                                       default='')
    cau_hoi = models.JSONField('Câu hỏi bổ sung của đợt đăng ký', default=list, blank=True,
                               help_text='Câu hỏi riêng từng đợt trên form đăng ký (xem dangky/cau_hoi.py)')
    updated_by = models.CharField(max_length=150, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Cấu hình lớp bồi dưỡng'

    def __str__(self):
        return self.get_loai_display()

    @property
    def hinh_thuc(self):
        return [m for m, on in (('OFFLINE', self.cho_truc_tiep), ('ONLINE', self.cho_truc_tuyen)) if on]


class DangKyBoiDuong(models.Model):
    class TrangThai(models.TextChoices):
        DA_DANG_KY = 'DA_DANG_KY', 'Đã đăng ký'
        DA_DOI_SOAT = 'DA_DOI_SOAT', 'Đã đối soát'
        BAO_LUU = 'BAO_LUU', 'Bảo lưu học phí'
        DA_XEP_LOP = 'DA_XEP_LOP', 'Đã xếp lớp'
        HUY = 'HUY', 'Đã hủy'

    CON_HIEU_LUC = ('DA_DANG_KY', 'DA_DOI_SOAT', 'BAO_LUU')     # chưa có lớp
    DA_NOP = ('DA_DOI_SOAT', 'BAO_LUU')

    loai = models.CharField('Loại lớp', max_length=10, choices=LOAI_BD)
    ma_sv = models.CharField('MSSV', max_length=50)
    ho_ten = models.CharField('Họ và tên', max_length=255)
    lop = models.CharField('Lớp', max_length=100, blank=True, default='')
    khoa = models.CharField('Khóa', max_length=50, blank=True, default='')
    sdt = models.CharField('SĐT', max_length=16, blank=True, default='')
    email = models.CharField('Email', max_length=254, blank=True, default='')
    hinh_thuc = models.CharField('Hình thức học', max_length=8, choices=LearningMode.choices)
    ghi_chu = models.CharField('Ghi chú của sinh viên', max_length=255, blank=True, default='')
    trang_thai = models.CharField(max_length=12, choices=TrangThai.choices, default=TrangThai.DA_DANG_KY)
    ngay_dang_ky = models.DateTimeField(auto_now_add=True)
    ngay_doi_soat = models.DateTimeField(null=True, blank=True)
    nguoi_doi_soat = models.CharField(max_length=150, blank=True, default='')
    ly_do = models.CharField('Ghi chú của cán bộ', max_length=255, blank=True, default='')
    # Sinh viên hoãn học ở đợt trước, đã nộp học phí (như Câu 8 form TATCPlus): không phải nộp lại, chờ Trung tâm xác nhận
    bao_luu_tu = models.CharField('Bảo lưu từ đợt', max_length=120, blank=True, default='')
    tra_loi = models.JSONField('Câu trả lời câu hỏi bổ sung', default=list, blank=True)
    so_tien_da_nop = models.PositiveIntegerField('Số tiền đã nộp', null=True, blank=True)
    ma_giao_dich = models.CharField('Mã giao dịch ngân hàng', max_length=60, blank=True, default='')
    # Đợt phân lớp đang chứa đăng ký này (null = còn trong danh sách chờ).
    dot = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name='dang_ky_bd')
    cap_nhat = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['ngay_dang_ky', 'id']
        verbose_name = 'Đăng ký lớp bồi dưỡng'
        constraints = [models.UniqueConstraint(
            fields=['loai', 'ma_sv'], condition=models.Q(trang_thai__in=['DA_DANG_KY', 'DA_DOI_SOAT', 'BAO_LUU']),
            name='dkbd_mot_dang_ky_hieu_luc')]
        indexes = [models.Index(fields=['loai', 'trang_thai']), models.Index(fields=['ma_sv'])]

    def __str__(self):
        return f'{self.ma_dang_ky} {self.ma_sv}'

    TIEN_TO = {'CDR_TH': 'TH', 'CDR_NN': 'NN', 'TATCPLUS': 'TA'}

    @property
    def ma_dang_ky(self):
        return f"{self.TIEN_TO.get(self.loai, 'BD')}{self.pk or 0:05d}"


class TaiKhoanHocPhi(models.Model):
    """Tài khoản nhận học phí lớp bồi dưỡng / TATCPlus của Trung tâm (một bản ghi pk=1) – tạo mã VietQR. Khác tài
    khoản nhận lệ phí thi CĐR (của Nhà trường, cấu hình ở exam-service)."""
    ngan_hang_bin = models.CharField('Mã BIN ngân hàng (NAPAS)', max_length=8, blank=True, default='')
    so_tai_khoan = models.CharField('Số tài khoản', max_length=30, blank=True, default='')
    ten_tai_khoan = models.CharField('Tên chủ tài khoản', max_length=120, blank=True, default='')
    nguoi_cap_nhat = models.CharField(max_length=150, blank=True, default='')
    cap_nhat_luc = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tài khoản nhận học phí'

    @classmethod
    def lay(cls):
        return cls.objects.get_or_create(pk=1)[0]


class GiaoDichHocPhi(models.Model):
    """Giao dịch tiền vào đã đọc từ file sao kê tài khoản Trung tâm và liên quan đến một đăng ký. Lưu để không ghi nhận
    một giao dịch hai lần. Giao dịch không liên quan (lệ phí khác, thu khác) không lưu."""
    KET_QUA = [('KHOP', 'Khớp – đã xác nhận'), ('THIEU_TIEN', 'Chuyển thiếu'), ('DA_NOP', 'Đăng ký đã nộp trước đó')]
    ma_giao_dich = models.CharField(max_length=60, unique=True)
    so_tien = models.PositiveIntegerField()
    noi_dung = models.CharField(max_length=300, blank=True, default='')
    thoi_gian = models.CharField(max_length=40, blank=True, default='')
    ket_qua = models.CharField(max_length=12, choices=KET_QUA)
    dang_ky = models.ForeignKey(DangKyBoiDuong, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='giao_dich')
    nguoi_xu_ly = models.CharField(max_length=150, blank=True, default='')
    tao_luc = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-tao_luc', '-id']
        verbose_name = 'Giao dịch học phí'


# =========================================================== NGÀY NGHỈ (V16) VÀ ĐỀ XUẤT CỦA SINH VIÊN (V17)
class Holiday(models.Model):
    """Ngày nghỉ chung của Trung tâm, áp dụng cho mọi đợt và mọi nhóm. Lịch gốc của nhóm không bị sửa:
    buổi học trùng ngày nghỉ chỉ bị ẩn khỏi lịch tuần và không tính vào số buổi học thực tế."""
    name = models.CharField('Tên ngày nghỉ', max_length=100)
    start_date = models.DateField('Từ ngày')
    end_date = models.DateField('Đến hết ngày')
    note = models.CharField('Ghi chú', max_length=255, blank=True, default='')
    created_by = models.CharField(max_length=150, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_date', 'end_date', 'name']
        verbose_name = 'Ngày nghỉ'
        constraints = [
            models.CheckConstraint(condition=models.Q(end_date__gte=models.F('start_date')), name='dk_holiday_end_after_start'),
            models.UniqueConstraint(fields=['name', 'start_date', 'end_date'], name='dk_holiday_unique')]

    def __str__(self):
        return self.name

    @property
    def days(self):
        return (self.end_date - self.start_date).days + 1


class StudentRequest(models.Model):
    """Đề xuất của sinh viên: đổi hình thức học hoặc bảo lưu sang đợt sau. Chỉ có hiệu lực khi cán bộ duyệt."""
    class Kind(models.TextChoices):
        MODE = 'MODE', 'Đổi hình thức học'
        DEFER = 'DEFER', 'Bảo lưu đợt sau'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Chờ duyệt'
        APPROVED = 'APPROVED', 'Đã duyệt'
        REJECTED = 'REJECTED', 'Từ chối'
        WITHDRAWN = 'WITHDRAWN', 'Đã rút'
        REVOKED = 'REVOKED', 'Đã hủy bảo lưu'

    student = models.ForeignKey(CampaignStudent, on_delete=models.CASCADE, related_name='requests')
    kind = models.CharField('Nội dung', max_length=8, choices=Kind.choices)
    old_mode = models.CharField(max_length=8, choices=LearningMode.choices, blank=True, default='')
    new_mode = models.CharField(max_length=8, choices=LearningMode.choices, blank=True, default='')
    reason = models.CharField('Lý do', max_length=500)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decision_note = models.CharField('Phản hồi của Trung tâm', max_length=255, blank=True, default='')
    decided_by = models.CharField(max_length=150, blank=True, default='')
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'Đề xuất của sinh viên'
        constraints = [models.UniqueConstraint(fields=['student'], condition=models.Q(status='PENDING'),
                                               name='dk_one_pending_request')]
        indexes = [models.Index(fields=['status', 'kind'])]

    def __str__(self):
        return f'{self.student} – {self.summary}'

    @property
    def summary(self):
        if self.kind == self.Kind.MODE:
            return f'Đổi {self.get_old_mode_display() or "?"} → {self.get_new_mode_display() or "?"}'
        return self.get_kind_display()
