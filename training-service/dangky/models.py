"""Đăng ký lớp Trình độ ngoại ngữ (TĐNN) theo đợt.

Ghép từ ứng dụng "class-registration-standalone" (bản v11):
- Mỗi đợt có danh sách sinh viên đã đóng tiền riêng (whitelist) và bộ Nhóm / TKB riêng.
- Cột "Số SV" trong file TKB = sĩ số kế hoạch của Nhóm (không chặn cứng khi đổi nhóm, chỉ cảnh báo vượt).
- Mỗi sinh viên chỉ thuộc một Nhóm trong một đợt (Registration OneToOne với CampaignStudent).
- Sinh viên đăng nhập cổng thông tin; Gateway đối chiếu MSSV (tên đăng nhập) với danh sách của đợt.
"""
from django.core.exceptions import ValidationError
from django.db import models


class Campaign(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Nháp'
        SCHEDULED = 'SCHEDULED', 'Chờ mở'
        OPEN = 'OPEN', 'Đang mở'
        CLOSED = 'CLOSED', 'Đã đóng'

    name = models.CharField('Tên đợt', max_length=200)
    semester = models.CharField('Học kỳ', max_length=50, blank=True)
    academic_year = models.CharField('Năm học', max_length=50, blank=True)
    start_at = models.DateTimeField('Mở đăng ký', null=True, blank=True)
    end_at = models.DateTimeField('Đóng đăng ký', null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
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
    date_of_birth = models.DateField('Ngày sinh')
    gender = models.CharField('Phái', max_length=20, blank=True)
    administrative_class = models.CharField('Mã lớp', max_length=100, blank=True)
    # Hai cột của báo cáo DanhsachTATC để xuất lại đúng cấu trúc.
    hl = models.CharField('HL', max_length=20, blank=True)
    note = models.CharField('Ghi chú', max_length=255, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['campaign', 'student_code'], name='dk_uniq_campaign_student')]
        indexes = [models.Index(fields=['campaign', 'student_code']), models.Index(fields=['student_code'])]

    def __str__(self):
        return f'{self.student_code} - {self.full_name}'


class ClassGroup(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='groups')
    group_code = models.CharField('Nhóm', max_length=50)
    subject_code = models.CharField('Mã môn', max_length=50, blank=True)
    subject_name = models.CharField('Tên môn', max_length=255, blank=True)
    capacity = models.PositiveIntegerField('Sĩ số kế hoạch')   # = cột "Số SV" của TKB
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['campaign', 'group_code'], name='dk_uniq_campaign_group')]
        ordering = ['group_code']

    def __str__(self):
        return f'{self.campaign} / Nhóm {self.group_code}'


class ClassSchedule(models.Model):
    group = models.ForeignKey(ClassGroup, on_delete=models.CASCADE, related_name='schedules')
    day_of_week = models.PositiveSmallIntegerField('Thứ')          # 2..7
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
        if self.student_id and self.group_id and self.student.campaign_id != self.group.campaign_id:
            raise ValidationError('Không thể đăng ký sinh viên sang nhóm của đợt khác.')
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.student} -> {self.group}'
