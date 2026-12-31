import unicodedata

from django.db import models

# Điểm đạt (thang 100) theo quy định của Trung tâm:
#   Thi đánh giá năng lực TA đầu vào (TĐNN) >= 50, CĐR Ngoại ngữ >= 90, CĐR Tin học >= 50
#   Kết quả học Tiếng Anh tăng cường (TATC): chuyên cần Đạt VÀ điểm kiểm tra >= 50
#   -> đủ điều kiện học tiếng Anh chính khóa (giống TĐNN đạt). TATC không tính chuẩn đầu ra.
DIEM_DAT = {
    'TA_DAU_VAO': 50.0,
    'CDR_NGOAI_NGU': 90.0,
    'CDR_TIN_HOC': 50.0,
    'TATC': 50.0,
}
KET_LUAN_TATC = ('Đủ điều kiện học tiếng Anh chính khóa', 'Không đủ điều kiện học tiếng Anh chính khóa')


def _bo_dau(text):
    text = str(text or '').lower().replace('đ', 'd')
    return ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')


def chuyen_can_dat(chuyen_can):
    """'Đạt' -> True; 'Không đạt' / 'Không Đạt' / 'không Đạt' -> False; bỏ trống -> None (không xét)."""
    v = _bo_dau(chuyen_can).replace(' ', '')
    if not v:
        return None
    return v == 'dat'


def tinh_ket_qua_dat(mon_thi, diem_tong, xep_loai='', ghi_chu='', diem_dat=None, chuyen_can=''):
    """Đạt khi có điểm, không vắng thi / huỷ kết quả và điểm tổng >= điểm đạt.
    diem_dat: điểm đạt riêng của đợt (Hội đồng kiểm tra quyết định – QĐ 1164 Điều 6, sửa đổi QĐ 2323);
    bỏ trống thì dùng mức mặc định của môn.
    TATC: thêm điều kiện chuyên cần Đạt (cột "Chuyên cần" của file kết quả học)."""
    if diem_tong is None:
        return False
    if mon_thi == 'TATC' and chuyen_can_dat(chuyen_can) is False:
        return False
    xl = _bo_dau(xep_loai)
    gc = _bo_dau(ghi_chu)
    if 'vang thi' in xl or 'vang thi' in gc or 'huy' in xl or 'huy kq' in gc or 'vpqc' in gc:
        return False
    nguong = float(diem_dat) if diem_dat is not None else DIEM_DAT.get(mon_thi, 50.0)
    return float(diem_tong) >= nguong

class DotThi(models.Model):
    """Mỗi đợt thi là MỘT môn: tạo đợt (đợt số, năm học, môn) rồi import lịch thi / điểm vào đợt."""
    LOAI_CHOICES = [
        ('CDR_TH', 'Chuẩn đầu ra Công nghệ thông tin'),
        ('CDR_NN', 'Chuẩn đầu ra Ngoại ngữ'),
        ('TDNN', 'Trình độ ngoại ngữ'),
        ('TATC', 'Kết quả học Tiếng Anh tăng cường (TATC)'),
    ]
    # Môn thi (LichSuThi.mon_thi) tương ứng với loại đợt. 'TIN_CHI' là mã cũ của TĐNN.
    MON_THEO_LOAI = {
        'CDR_TH': 'CDR_TIN_HOC',
        'CDR_NN': 'CDR_NGOAI_NGU',
        'TDNN': 'TA_DAU_VAO',
        'TIN_CHI': 'TA_DAU_VAO',
        'TATC': 'TATC',
    }
    ma_dot = models.CharField(max_length=20, unique=True)
    ten_dot = models.CharField(max_length=200)
    ngay_bat_dau = models.DateField()
    ngay_ket_thuc = models.DateField()
    loai = models.CharField('Môn thi', max_length=20, choices=LOAI_CHOICES)
    so_dot = models.PositiveSmallIntegerField('Đợt số', null=True, blank=True)
    nam_hoc = models.CharField('Năm học', max_length=9, blank=True, default='')
    thi_thu = models.BooleanField('Thi thử', default=False)
    diem_dat = models.FloatField('Điểm đạt của đợt (Hội đồng quyết định)', null=True, blank=True,
                                 help_text='Bỏ trống: CĐR NN 90, CĐR CNTT 50, TĐNN 50, TATC 50')
    so_qd_cong_nhan = models.CharField('Số QĐ công nhận kết quả', max_length=100, blank=True, default='')
    ngay_qd_cong_nhan = models.DateField('Ngày QĐ công nhận kết quả', null=True, blank=True,
                                         help_text='Kết quả có hiệu lực 60 tháng kể từ ngày này (QĐ 2323)')

    # Điểm chuẩn (giữ để tương thích; điểm đạt thực tế lấy theo DIEM_DAT)
    diem_chuan_ngoai_ngu = models.FloatField(default=90.0)
    diem_liet_ngoai_ngu = models.FloatField(default=0.0)
    diem_chuan_tin_hoc = models.FloatField(default=50.0)
    diem_liet_tin_hoc = models.FloatField(default=0.0)

    # File thông báo (nếu có)
    file_thong_bao = models.FileField(upload_to='announcements/', blank=True, null=True)

    # Đăng ký dự thi trên Cổng (chỉ đợt CĐR CNTT / CĐR Ngoại ngữ). Lệ phí thi nộp vào tài khoản của Nhà trường.
    mo_dang_ky = models.BooleanField('Mở đăng ký dự thi trên Cổng', default=False)
    han_dang_ky = models.DateTimeField('Hạn đăng ký', null=True, blank=True)
    le_phi = models.PositiveIntegerField('Lệ phí thi đủ các phần (đồng)', null=True, blank=True)
    le_phi_bao_luu = models.PositiveIntegerField('Lệ phí thi bảo lưu một phần (đồng)', null=True, blank=True,
                                                 help_text='Bỏ trống: đợt này không nhận đăng ký thi bảo lưu')
    cac_dot_bao_luu = models.TextField('Các đợt được bảo lưu (mỗi dòng một đợt)', blank=True, default='',
                                       help_text='Bỏ trống: lấy các đợt cùng môn trong 24 tháng trước đợt này')
    huong_dan_nop_tien = models.TextField('Hướng dẫn nộp lệ phí', blank=True, default='')
    han_hoan_tien = models.DateTimeField('Hạn sinh viên tự hủy được hoàn lệ phí', null=True, blank=True,
                                         help_text='Bỏ trống: lấy theo hạn đăng ký')
    cau_hoi = models.JSONField('Câu hỏi bổ sung của đợt', default=list, blank=True,
                               help_text='Câu hỏi riêng từng đợt trên form đăng ký (xem exams/cau_hoi.py)')
    nguong_bao_luu_1 = models.FloatField('Điểm tối thiểu của Phần 1 được bảo lưu', null=True, blank=True,
                                         help_text='Trắc nghiệm (CNTT) / Nghe + Đọc + Viết (NN). Bỏ trống: chỉ hiện điểm')
    nguong_bao_luu_2 = models.FloatField('Điểm tối thiểu của Phần 2 được bảo lưu', null=True, blank=True,
                                         help_text='Thực hành (CNTT) / Nói (NN). Bỏ trống: chỉ hiện điểm')

    class Meta:
        ordering = ['-ngay_bat_dau', '-id']

    @property
    def mon_thi(self):
        return self.MON_THEO_LOAI.get(self.loai, 'CDR_NGOAI_NGU')

    def __str__(self):
        return self.ten_dot


class LichSuThi(models.Model):
    MON_THI_CHOICES = [
        ('TA_DAU_VAO', 'Trình độ ngoại ngữ (TĐNN)'),
        ('CDR_NGOAI_NGU', 'Chuẩn đầu ra Ngoại ngữ'),
        ('CDR_TIN_HOC', 'Chuẩn đầu ra CNTT'),
        ('TATC', 'Tiếng Anh tăng cường (TATC)'),
    ]
    sinh_vien_id = models.IntegerField()
    dot_thi = models.ForeignKey(DotThi, on_delete=models.CASCADE, related_name='lich_su_thi')
    mon_thi = models.CharField(max_length=20, choices=MON_THI_CHOICES, default='CDR_NGOAI_NGU')
    
    # Thông tin lịch thi
    sbd = models.CharField(max_length=50, blank=True, null=True)
    ngay_thi = models.CharField(max_length=50, blank=True, null=True)
    ca_thi = models.CharField(max_length=50, blank=True, null=True)
    phong_thi = models.CharField(max_length=50, blank=True, null=True)
    ngay_thi_2 = models.CharField(max_length=50, blank=True, null=True)
    ca_thi_2 = models.CharField(max_length=50, blank=True, null=True)
    phong_thi_2 = models.CharField(max_length=50, blank=True, null=True)
    
    # Điểm thành phần
    diem_thanh_phan_1 = models.FloatField(null=True, blank=True)  # Nghe / Trắc nghiệm
    diem_thanh_phan_2 = models.FloatField(null=True, blank=True)  # Đọc / Thực hành
    diem_thanh_phan_3 = models.FloatField(null=True, blank=True)  # Viết
    diem_thanh_phan_4 = models.FloatField(null=True, blank=True)  # Nói
    diem_tong = models.FloatField(null=True, blank=True)
    xep_loai = models.CharField(max_length=100, null=True, blank=True)
    ghi_chu = models.TextField(null=True, blank=True)
    
    # Riêng kết quả học TATC (để trống với các môn thi khác)
    chuyen_can = models.CharField('Chuyên cần', max_length=20, blank=True, default='')
    nhom = models.CharField('Nhóm lớp', max_length=50, blank=True, default='')
    giang_vien = models.CharField('Giảng viên', max_length=100, blank=True, default='')

    ket_qua_dat = models.BooleanField(default=False)
    co_bao_luu = models.BooleanField(default=False)
    so_lan_thi = models.IntegerField(default=1)
    so_lan_bao_luu = models.IntegerField(default=0)
    mat_khau = models.CharField(max_length=20, blank=True)
    
    ngay_cap_nhat = models.DateTimeField(auto_now=True)

    @property
    def diem_dat(self):
        return DIEM_DAT.get(self.mon_thi, 50.0)

    def save(self, *args, **kwargs):
        # Kết quả luôn tính theo điểm đạt của môn -> import, sửa tay hay API đều nhất quán
        dot = self.dot_thi if self.dot_thi_id else None
        self.ket_qua_dat = tinh_ket_qua_dat(self.mon_thi, self.diem_tong, self.xep_loai, self.ghi_chu,
                                            getattr(dot, 'diem_dat', None), self.chuyen_can)
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'ket_qua_dat' not in update_fields:
            kwargs['update_fields'] = list(update_fields) + ['ket_qua_dat']
        super().save(*args, **kwargs)

    def __str__(self):
        return f"SV {self.sinh_vien_id} - {self.get_mon_thi_display()} - {self.dot_thi.ten_dot}"


class BaoLuuDiem(models.Model):
    LOAI_CHOICES = [
        ('NN', 'Ngoại ngữ'),
        ('TH', 'Tin học'),
    ]
    
    sinh_vien_id = models.IntegerField()
    dot_thi = models.ForeignKey(DotThi, on_delete=models.CASCADE)
    loai = models.CharField(max_length=2, choices=LOAI_CHOICES, default='NN')
    
    # Điểm từng phần (dùng chung cho cả ngoại ngữ và tin học)
    diem_phan_1 = models.FloatField(null=True, blank=True)  # NN: Nghe, TH: Trắc nghiệm
    diem_phan_2 = models.FloatField(null=True, blank=True)  # NN: Đọc, TH: Word
    diem_phan_3 = models.FloatField(null=True, blank=True)  # NN: Viết, TH: Excel
    diem_phan_4 = models.FloatField(null=True, blank=True)  # NN: Nói, TH: PowerPoint
    
    # Danh sách phần đạt (lưu CSV)
    danh_sach_phan = models.CharField(max_length=100, blank=True)
    
    # Tổng điểm bảo lưu (có thể là tổng các điểm đạt)
    diem_bao_luu = models.FloatField(default=0)
    
    # Thời hạn bảo lưu (tính từ ngày thi)
    ngay_het_han = models.DateField(null=True, blank=True)
    
    # Trạng thái: ACTIVE, EXPIRED, USED
    trang_thai = models.CharField(max_length=20, default='ACTIVE')
    ngay_tao = models.DateTimeField(auto_now_add=True)
    ngay_cap_nhat = models.DateTimeField(auto_now=True)



class CauHinhLePhi(models.Model):
    """Tài khoản nhận lệ phí thi của Nhà trường (một bản ghi pk=1) – dùng để tạo mã VietQR cho từng đăng ký."""
    ngan_hang_bin = models.CharField('Mã BIN ngân hàng (NAPAS)', max_length=8, blank=True, default='')
    so_tai_khoan = models.CharField('Số tài khoản', max_length=30, blank=True, default='')
    ten_tai_khoan = models.CharField('Tên chủ tài khoản', max_length=120, blank=True, default='')
    mau_noi_dung = models.CharField('Cú pháp nội dung chuyển khoản', max_length=100, blank=True,
                                    default='{MSSV}.{HOTEN}.{SDT}.{MA}')
    nguoi_cap_nhat = models.CharField(max_length=150, blank=True, default='')
    cap_nhat_luc = models.DateTimeField(auto_now=True)

    @classmethod
    def lay(cls):
        return cls.objects.get_or_create(pk=1)[0]


class DangKyThi(models.Model):
    """Sinh viên đăng ký dự thi một đợt CĐR (thay Google Forms). Lệ phí nộp vào tài khoản Nhà trường bằng mã VietQR;
    Trung tâm đối soát (sao kê / báo có của ngân hàng) rồi xác nhận "Đã nộp lệ phí". Hủy sau khi nộp -> hoàn lệ phí."""

    class TrangThai(models.TextChoices):
        DA_DANG_KY = 'DA_DANG_KY', 'Chờ nộp lệ phí'
        DA_DOI_SOAT = 'DA_DOI_SOAT', 'Đã nộp lệ phí'
        CHO_HOAN_TIEN = 'CHO_HOAN_TIEN', 'Chờ hoàn lệ phí'
        DA_HOAN_TIEN = 'DA_HOAN_TIEN', 'Đã hoàn lệ phí'
        HUY = 'HUY', 'Đã hủy'

    class HinhThuc(models.TextChoices):
        TOAN_PHAN = 'TOAN_PHAN', 'Thi đủ các phần'
        BAO_LUU = 'BAO_LUU', 'Bảo lưu một phần, thi phần còn lại'

    CON_HIEU_LUC = ('DA_DANG_KY', 'DA_DOI_SOAT')

    dot = models.ForeignKey(DotThi, on_delete=models.PROTECT, related_name='dang_ky')
    sinh_vien_id = models.IntegerField(null=True, blank=True, db_index=True)
    ma_sv = models.CharField('MSSV', max_length=20, db_index=True)
    ho_ten = models.CharField(max_length=150)
    ngay_sinh = models.DateField(null=True, blank=True)
    lop = models.CharField(max_length=50, blank=True, default='')
    khoa = models.CharField('Khóa', max_length=20, blank=True, default='')
    sdt = models.CharField(max_length=20, blank=True, default='')
    email = models.CharField(max_length=150, blank=True, default='')
    ghi_chu = models.CharField('Ghi chú của sinh viên', max_length=255, blank=True, default='')
    # Theo form đăng ký: thi đủ (MS01 ngoại ngữ, MS02 CNTT) hoặc bảo lưu một phần (MS03, MS04) – quyết định lệ phí
    hinh_thuc = models.CharField('Hình thức dự thi', max_length=10, choices=HinhThuc.choices,
                                 default=HinhThuc.TOAN_PHAN)
    dot_bao_luu = models.CharField('Đợt có kết quả bảo lưu', max_length=100, blank=True, default='')
    phan_bao_luu = models.CharField('Phần được bảo lưu', max_length=10, blank=True, default='')
    tra_loi = models.JSONField('Câu trả lời câu hỏi bổ sung', default=list, blank=True)
    trang_thai = models.CharField(max_length=14, choices=TrangThai.choices, default=TrangThai.DA_DANG_KY, db_index=True)
    ly_do = models.CharField('Ghi chú của cán bộ / lý do', max_length=255, blank=True, default='')
    nguoi_tao = models.CharField('Cán bộ nhập hộ', max_length=150, blank=True, default='')
    # Nộp lệ phí
    so_tien_da_nop = models.PositiveIntegerField(null=True, blank=True)
    ma_giao_dich = models.CharField('Mã giao dịch ngân hàng', max_length=60, blank=True, default='')
    nguoi_doi_soat = models.CharField(max_length=150, blank=True, default='')
    ngay_doi_soat = models.DateTimeField(null=True, blank=True)
    # Hoàn lệ phí (Phòng Tài chính – Kế toán hoàn về tài khoản đã chuyển)
    so_tien_hoan = models.PositiveIntegerField(null=True, blank=True)
    ngay_yeu_cau_hoan = models.DateTimeField(null=True, blank=True)
    ngay_hoan = models.DateTimeField(null=True, blank=True)
    nguoi_hoan = models.CharField(max_length=150, blank=True, default='')
    ngay_dang_ky = models.DateTimeField(auto_now_add=True)
    ngay_cap_nhat = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-ngay_dang_ky', '-id']
        constraints = [models.UniqueConstraint(
            fields=['dot', 'ma_sv'], condition=models.Q(trang_thai__in=('DA_DANG_KY', 'DA_DOI_SOAT')),
            name='dkt_mot_dang_ky_hieu_luc_moi_dot')]

    @property
    def ma_dang_ky(self):
        return f'DT{self.pk:05d}' if self.pk else ''

    def __str__(self):
        return f'{self.ma_dang_ky} {self.ma_sv} {self.dot_id}'


class GiaoDichLePhi(models.Model):
    """Giao dịch báo có đã đọc (từ file sao kê hoặc API báo có của ngân hàng). Lưu để không ghi nhận một giao dịch
    hai lần và để tra lại khi hoàn tiền. Không lưu số tài khoản người chuyển."""
    NGUON = [('SAO_KE', 'File sao kê'), ('API', 'Báo có của ngân hàng')]
    KET_QUA = [('KHOP', 'Khớp – đã xác nhận'), ('THIEU_TIEN', 'Chuyển thiếu'), ('DA_NOP', 'Đăng ký đã nộp trước đó'),
               ('KHONG_KHOP', 'Không tìm thấy đăng ký')]
    ma_giao_dich = models.CharField(max_length=60, unique=True)
    so_tien = models.PositiveIntegerField()
    noi_dung = models.CharField(max_length=300, blank=True, default='')
    thoi_gian = models.CharField(max_length=40, blank=True, default='')
    nguon = models.CharField(max_length=10, choices=NGUON)
    ket_qua = models.CharField(max_length=12, choices=KET_QUA)
    dang_ky = models.ForeignKey(DangKyThi, null=True, blank=True, on_delete=models.SET_NULL, related_name='giao_dich')
    nguoi_xu_ly = models.CharField(max_length=150, blank=True, default='')
    tao_luc = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-tao_luc', '-id']
