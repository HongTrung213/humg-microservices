from rest_framework import serializers
from .models import DanhMucChungChi, ChungChi


class DanhMucChungChiSerializer(serializers.ModelSerializer):
    class Meta:
        model = DanhMucChungChi
        fields = '__all__'


class ChungChiSerializer(serializers.ModelSerializer):
    # ✅ Trả nested danh_muc (dict) thay vì chỉ id
    danh_muc = DanhMucChungChiSerializer(read_only=True)
    danh_muc_id = serializers.PrimaryKeyRelatedField(
        queryset=DanhMucChungChi.objects.all(),
        source='danh_muc',
        write_only=True,
        required=False,
    )

    trang_thai_display = serializers.CharField(source='get_trang_thai_display', read_only=True)
    hinh_thuc_xac_thuc_display = serializers.CharField(source='get_hinh_thuc_xac_thuc_display', read_only=True)

    class Meta:
        model = ChungChi
        fields = '__all__'

    def validate(self, attrs):
        # QĐ 1763 Điều 8 khoản 1 điểm d: chưa xác thực thì chưa được công nhận
        trang_thai = attrs.get('trang_thai', getattr(self.instance, 'trang_thai', None))
        hinh_thuc = attrs.get('hinh_thuc_xac_thuc', getattr(self.instance, 'hinh_thuc_xac_thuc', ''))
        dang_duyet = trang_thai == 'DAT' and (self.instance is None or self.instance.trang_thai != 'DAT'
                                               or 'hinh_thuc_xac_thuc' in attrs)
        if dang_duyet and not hinh_thuc:
            raise serializers.ValidationError({'hinh_thuc_xac_thuc': 'Phải xác thực chứng chỉ trước khi công nhận (QĐ 1763 Điều 8).'})
        if dang_duyet and not attrs.get('ngay_xac_thuc') and not getattr(self.instance, 'ngay_xac_thuc', None):
            from django.utils import timezone
            attrs['ngay_xac_thuc'] = timezone.now()
        if trang_thai == 'DAT':
            attrs['da_xet_duyet'] = True
        dm = attrs.get('danh_muc') or getattr(self.instance, 'danh_muc', None)
        ht = (attrs.get('hinh_thuc_thi') or '').lower()
        if 'home' in ht and trang_thai == 'DAT':
            raise serializers.ValidationError({'hinh_thuc_thi': 'Không công nhận chứng chỉ thi tại nhà (Home Edition) – QĐ 2323.'})
        ngay_cap = attrs.get('ngay_cap') or getattr(self.instance, 'ngay_cap', None)
        if dm and dm.cong_nhan_tu and ngay_cap and ngay_cap < dm.cong_nhan_tu and trang_thai == 'DAT':
            raise serializers.ValidationError({'ngay_cap': f'Chứng chỉ này chỉ được công nhận nếu cấp từ {dm.cong_nhan_tu:%d/%m/%Y}.'})
        return attrs