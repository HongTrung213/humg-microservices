import os

from rest_framework import serializers
from .models import ThongBao, CanhBao, YeuCauHoTro, PhanHoiYeuCau


class ThongBaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ThongBao
        fields = '__all__'


class CanhBaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CanhBao
        fields = '__all__'


class PhanHoiYeuCauSerializer(serializers.ModelSerializer):
    ten_tep = serializers.SerializerMethodField()

    class Meta:
        model = PhanHoiYeuCau
        fields = ['id', 'yeu_cau', 'noi_dung', 'nguoi_gui', 'la_sinh_vien', 'tep_dinh_kem', 'ten_tep', 'created_at']
        read_only_fields = ['yeu_cau']

    def get_ten_tep(self, obj):
        return os.path.basename(obj.tep_dinh_kem.name) if obj.tep_dinh_kem else ''


class YeuCauHoTroSerializer(serializers.ModelSerializer):
    phan_hoi = PhanHoiYeuCauSerializer(many=True, read_only=True)
    loai_display = serializers.CharField(source='get_loai_display', read_only=True)
    trang_thai_display = serializers.CharField(source='get_trang_thai_display', read_only=True)
    ten_tep = serializers.SerializerMethodField()
    so_phan_hoi = serializers.SerializerMethodField()

    class Meta:
        model = YeuCauHoTro
        fields = '__all__'

    def get_ten_tep(self, obj):
        return os.path.basename(obj.tep_dinh_kem.name) if obj.tep_dinh_kem else ''

    def get_so_phan_hoi(self, obj):
        return obj.phan_hoi.count()
