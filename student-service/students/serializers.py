import re
from rest_framework import serializers
from .models import KhoaHoc, HocKy, Khoa, NganhDaoTao, SinhVien


class KhoaHocSerializer(serializers.ModelSerializer):
    tien_to_mssv = serializers.CharField(read_only=True)

    class Meta:
        model = KhoaHoc
        fields = ['id', 'ma', 'nam_nhap_hoc', 'nam_tot_nghiep_du_kien', 'ghi_chu', 'is_active', 'tien_to_mssv']

    def validate_ma(self, v):
        v = (v or '').strip().upper()
        if not re.fullmatch(r'K\d{2,3}', v):
            raise serializers.ValidationError('Mã khóa dạng K68.')
        return v

    def validate(self, data):
        ma = data.get('ma', getattr(self.instance, 'ma', ''))
        nam = data.get('nam_nhap_hoc', getattr(self.instance, 'nam_nhap_hoc', None))
        if nam and not 1956 <= nam <= 2100:
            raise serializers.ValidationError({'nam_nhap_hoc': 'Năm nhập học không hợp lệ.'})
        if ma and nam and int(ma[1:]) != nam - 1955:      # quy ước HUMG: K68 nhập học 2023
            raise serializers.ValidationError({'nam_nhap_hoc': f'{ma} ứng với năm nhập học {1955 + int(ma[1:])}.'})
        tn = data.get('nam_tot_nghiep_du_kien', getattr(self.instance, 'nam_tot_nghiep_du_kien', None))
        if tn and nam and tn <= nam:
            raise serializers.ValidationError({'nam_tot_nghiep_du_kien': 'Năm tốt nghiệp phải sau năm nhập học.'})
        return data


class HocKySerializer(serializers.ModelSerializer):
    nam_hoc = serializers.CharField(max_length=20)        # nhận "2026 – 2027", chuẩn hoá về "2026-2027"
    ten = serializers.CharField(read_only=True)
    loai_label = serializers.CharField(source='get_loai_display', read_only=True)

    class Meta:
        model = HocKy
        fields = ['id', 'nam_hoc', 'loai', 'loai_label', 'ten', 'ngay_bat_dau', 'ngay_ket_thuc', 'ghi_chu']
        validators = []

    def validate_nam_hoc(self, v):
        v = re.sub(r'\s*[-–]\s*', '-', (v or '').strip())
        m = re.fullmatch(r'(\d{4})-(\d{4})', v)
        if not m or int(m.group(2)) != int(m.group(1)) + 1:
            raise serializers.ValidationError('Năm học dạng 2026-2027.')
        return v

    def validate(self, data):
        nam = data.get('nam_hoc', getattr(self.instance, 'nam_hoc', ''))
        loai = data.get('loai', getattr(self.instance, 'loai', ''))
        bd = data.get('ngay_bat_dau', getattr(self.instance, 'ngay_bat_dau', None))
        kt = data.get('ngay_ket_thuc', getattr(self.instance, 'ngay_ket_thuc', None))
        if bd and kt and kt < bd:
            raise serializers.ValidationError({'ngay_ket_thuc': 'Ngày kết thúc phải từ ngày bắt đầu trở đi.'})
        dup = HocKy.objects.filter(nam_hoc=nam, loai=loai)
        if self.instance:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise serializers.ValidationError({'loai': 'Học kỳ này đã có trong danh mục.'})
        return data


class KhoaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Khoa
        fields = '__all__'


class NganhDaoTaoSerializer(serializers.ModelSerializer):
    khoa = KhoaSerializer(read_only=True)
    # Cho phép gán khoa khi tạo/sửa ngành (trường `khoa` ở trên chỉ để đọc)
    khoa_id = serializers.PrimaryKeyRelatedField(
        source='khoa', queryset=Khoa.objects.all(),
        write_only=True, required=False, allow_null=True,
    )

    class Meta:
        model = NganhDaoTao
        fields = '__all__'


class SinhVienSerializer(serializers.ModelSerializer):
    # Nested objects cho portal
    khoa_info = KhoaSerializer(source='khoa', read_only=True)
    nganh_info = NganhDaoTaoSerializer(source='nganh', read_only=True)

    class Meta:
        model = SinhVien
        fields = '__all__'