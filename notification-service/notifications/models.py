from django.db import models

class ThongBao(models.Model):
    tieu_de = models.CharField(max_length=200)
    noi_dung = models.TextField()
    loai = models.CharField(max_length=20, choices=[('SYSTEM','Hệ thống'),('ACADEMIC','Học vụ')])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.tieu_de

class CanhBao(models.Model):
    MUC_DO = [('LOW', 'Thấp'), ('MEDIUM', 'Trung bình'), ('HIGH', 'Cao')]
    sinh_vien_id = models.IntegerField(db_index=True)
    ma_sv = models.CharField(max_length=20, blank=True, default='')
    ho_ten = models.CharField(max_length=150, blank=True, default='')
    email = models.CharField(max_length=254, blank=True, default='')
    tieu_de = models.CharField(max_length=200)
    noi_dung = models.TextField()
    ly_do = models.TextField('Lý do (tiêu chí nguy cơ)', blank=True, default='')
    muc_do = models.CharField(max_length=20, choices=MUC_DO, default='MEDIUM')
    gui_email = models.BooleanField(default=False)
    da_gui = models.BooleanField(default=False)
    ngay_gui = models.DateTimeField(null=True, blank=True)
    loi_gui = models.CharField(max_length=255, blank=True, default='')
    da_xem = models.BooleanField('Sinh viên đã xem', default=False)
    dot_gui = models.CharField('Mã lượt gửi', max_length=40, blank=True, default='', db_index=True)
    nguoi_gui = models.CharField(max_length=150, blank=True, default='')
    tu_dong = models.BooleanField('Gửi tự động', default=False)
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f"{self.tieu_de} - SV {self.sinh_vien_id}"


class YeuCauHoTro(models.Model):
    """Yêu cầu hỗ trợ của sinh viên gửi Trung tâm (theo dõi trạng thái, trao đổi hai chiều)."""
    LOAI = [
        ('CHUNG_CHI', 'Nộp / duyệt chứng chỉ'),
        ('DIEM_THI', 'Điểm thi, phúc khảo'),
        ('LICH_THI', 'Lịch thi, đăng ký thi'),
        ('MIEN_CDR', 'Xét miễn chuẩn đầu ra'),
        ('BAO_LUU', 'Bảo lưu kết quả'),
        ('LOP_BOI_DUONG', 'Lớp bồi dưỡng'),
        ('TAI_KHOAN', 'Tài khoản, thông tin cá nhân'),
        ('KHAC', 'Khác'),
    ]
    TRANG_THAI = [('MOI', 'Mới gửi'), ('DANG_XU_LY', 'Đang xử lý'), ('DA_TRA_LOI', 'Đã trả lời'), ('DONG', 'Đã đóng')]
    sinh_vien_id = models.IntegerField(db_index=True)
    ma_sv = models.CharField(max_length=20, blank=True, default='')
    ho_ten = models.CharField(max_length=150, blank=True, default='')
    email = models.CharField(max_length=254, blank=True, default='')
    loai = models.CharField(max_length=20, choices=LOAI, default='KHAC')
    tieu_de = models.CharField(max_length=200)
    noi_dung = models.TextField()
    tep_dinh_kem = models.FileField(upload_to='yeu_cau/%Y/%m/', blank=True, null=True)
    trang_thai = models.CharField(max_length=20, choices=TRANG_THAI, default='MOI', db_index=True)
    nguoi_xu_ly = models.CharField(max_length=150, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'#{self.pk} {self.tieu_de}'


class PhanHoiYeuCau(models.Model):
    yeu_cau = models.ForeignKey(YeuCauHoTro, on_delete=models.CASCADE, related_name='phan_hoi')
    noi_dung = models.TextField()
    nguoi_gui = models.CharField(max_length=150, blank=True, default='')
    la_sinh_vien = models.BooleanField(default=False)
    tep_dinh_kem = models.FileField(upload_to='yeu_cau/%Y/%m/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
