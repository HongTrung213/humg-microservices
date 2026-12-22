from rest_framework import serializers

from .models import AnhTaiLen, BaiViet, DanhMuc, QuickLink, Slider, TepDinhKem, VanBanQuyChe
from .validators import kiem_tra_anh, kiem_tra_tep


AN_VOI_KHACH = ('nguoi_dang', 'nguoi_sua', 'nguoi_tai_len', 'duong_dan')


def _la_can_bo(serializer):
    from .authentication import STAFF_ROLES
    req = serializer.context.get('request')
    return (getattr(getattr(req, 'user', None), 'role', '') or '') in STAFF_ROLES


class AnTruongNoiBoMixin:
    """Ẩn tài khoản người đăng / đường dẫn lưu trữ với khách và cổng thông tin (chỉ hiện tên hiển thị)."""

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if not _la_can_bo(self):
            for k in AN_VOI_KHACH:
                data.pop(k, None)
        return data


def media_url(f):
    """Đường dẫn tương đối /media/... (Gateway phục vụ) – không trả URL tuyệt đối theo host nội bộ của service."""
    return f'/media/{f.name}' if f and getattr(f, 'name', '') else ''


class DanhMucSerializer(serializers.ModelSerializer):
    so_bai_viet = serializers.SerializerMethodField()

    class Meta:
        model = DanhMuc
        fields = '__all__'

    def get_so_bai_viet(self, obj):
        """Cán bộ: mọi bài; khách / cổng thông tin: chỉ bài đang công khai."""
        qs = obj.cac_bai_viet.all()
        if not _la_can_bo(self):
            from django.utils import timezone
            qs = qs.filter(is_published=True, ngay_dang__lte=timezone.now())
        return qs.count()


class DanhMucGonSerializer(serializers.ModelSerializer):
    class Meta:
        model = DanhMuc
        fields = ['id', 'name', 'slug']


class TepDinhKemSerializer(AnTruongNoiBoMixin, serializers.ModelSerializer):
    la_pdf = serializers.BooleanField(read_only=True)
    duong_dan = serializers.SerializerMethodField()

    class Meta:
        model = TepDinhKem
        fields = ['id', 'bai_viet', 'van_ban', 'ten_goc', 'kich_thuoc', 'loai', 'hien_thi_pdf', 'thu_tu',
                  'luot_tai', 'nguoi_tai_len', 'created_at', 'la_pdf', 'duong_dan']
        read_only_fields = ['bai_viet', 'van_ban', 'kich_thuoc', 'loai', 'luot_tai', 'nguoi_tai_len', 'created_at']

    def get_duong_dan(self, obj):
        return obj.file.name if obj.file else ''

    def validate_ten_goc(self, v):
        v = (v or '').strip()
        if not v:
            raise serializers.ValidationError('Tên tệp không được để trống.')
        return v[:255]


class _AnhBiaMixin(serializers.Serializer):
    anh_bia = serializers.ImageField(required=False, allow_null=True, write_only=True)
    xoa_anh_bia = serializers.BooleanField(required=False, write_only=True, default=False)
    anh_bia_url = serializers.SerializerMethodField()
    anh_hien_thi = serializers.SerializerMethodField()

    def get_anh_bia_url(self, obj):
        return media_url(obj.anh_bia)

    def get_anh_hien_thi(self, obj):
        return media_url(obj.anh_bia) or obj.hinh_anh or ''

    def validate_anh_bia(self, f):
        if f:
            kiem_tra_anh(f)
        return f

    def validate_hinh_anh(self, v):
        """Ảnh bìa dạng URL: liên kết http(s) hoặc ảnh đã tải lên thư viện (/media/cms/...)."""
        v = (v or '').strip()
        if v and not v.startswith(('http://', 'https://', '/media/cms/')):
            raise serializers.ValidationError('Đường dẫn ảnh phải bắt đầu bằng http(s):// hoặc chọn từ thư viện ảnh.')
        return v


READ_ONLY_BAI = ['nguoi_dang', 'nguoi_sua', 'ten_nguoi_sua', 'luot_xem', 'luot_chia_se', 'created_at', 'updated_at']


class BaiVietSerializer(AnTruongNoiBoMixin, _AnhBiaMixin, serializers.ModelSerializer):
    category = DanhMucGonSerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=DanhMuc.objects.all(), source='category', write_only=True, required=False, allow_null=True)
    tep_dinh_kem = TepDinhKemSerializer(many=True, read_only=True)
    trang_thai = serializers.CharField(read_only=True)
    slug = serializers.SlugField(max_length=220, required=False, allow_blank=True)
    hinh_anh = serializers.CharField(max_length=200, required=False, allow_blank=True)

    class Meta:
        model = BaiViet
        exclude = ['chuoi_tim_kiem']
        read_only_fields = READ_ONLY_BAI

    def validate_slug(self, v):
        v = (v or '').strip()
        if v and BaiViet.objects.filter(slug=v).exclude(pk=getattr(self.instance, 'pk', None)).exists():
            raise serializers.ValidationError('Đường dẫn (slug) này đã được bài viết khác dùng.')
        return v

    def _luu(self, validated, instance=None):
        xoa = validated.pop('xoa_anh_bia', False)
        if xoa and 'anh_bia' not in validated:
            validated['anh_bia'] = None
        return validated

    def create(self, validated):
        return super().create(self._luu(validated))

    def update(self, instance, validated):
        if not validated.get('slug'):
            validated.pop('slug', None)  # để trống khi sửa = giữ slug cũ
        return super().update(instance, self._luu(validated, instance))


class BaiVietGonSerializer(AnTruongNoiBoMixin, serializers.ModelSerializer):
    """Danh sách: bỏ nội dung đầy đủ cho nhẹ."""
    category = DanhMucGonSerializer(read_only=True)
    trang_thai = serializers.CharField(read_only=True)
    anh_hien_thi = serializers.SerializerMethodField()
    so_tep = serializers.SerializerMethodField()

    class Meta:
        model = BaiViet
        fields = ['id', 'tieu_de', 'slug', 'summary', 'hinh_anh', 'anh_hien_thi', 'category', 'is_published',
                  'noi_bat', 'ngay_dang', 'thu_tu', 'nguoi_dang', 'ten_nguoi_dang', 'don_vi_nguoi_dang',
                  'ten_nguoi_sua', 'luot_xem', 'luot_chia_se', 'trang_thai', 'so_tep', 'created_at', 'updated_at']

    def get_anh_hien_thi(self, obj):
        return media_url(obj.anh_bia) or obj.hinh_anh or ''

    def get_so_tep(self, obj):
        n = getattr(obj, 'so_tep', None)
        return n if n is not None else obj.tep_dinh_kem.count()


class SliderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Slider
        fields = '__all__'


class QuickLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuickLink
        fields = '__all__'


class VanBanQuyCheSerializer(AnTruongNoiBoMixin, serializers.ModelSerializer):
    tep_dinh_kem = TepDinhKemSerializer(many=True, read_only=True)
    file_url = serializers.SerializerMethodField()
    file_ten = serializers.SerializerMethodField()
    xoa_file = serializers.BooleanField(required=False, write_only=True, default=False)
    slug = serializers.SlugField(max_length=200, required=False, allow_blank=True)

    class Meta:
        model = VanBanQuyChe
        exclude = ['chuoi_tim_kiem']
        read_only_fields = ['nguoi_dang', 'luot_xem', 'created_at', 'updated_at']

    def get_file_url(self, obj):
        # Đường dẫn qua Gateway (kiểm tra quyền + buộc tải về với loại không an toàn), không lộ /media/
        return f'/quy-che/{obj.slug}/tep-goc/' if obj.file_dinh_kem else ''

    def get_file_ten(self, obj):
        import os
        return os.path.basename(obj.file_dinh_kem.name) if obj.file_dinh_kem else ''

    def to_representation(self, obj):
        data = super().to_representation(obj)
        data['file_dinh_kem'] = self.get_file_url(obj)  # giữ tên trường cũ cho template cũ
        return data

    def validate_file_dinh_kem(self, f):
        if f:
            kiem_tra_tep(f)
        return f

    def validate_slug(self, v):
        v = (v or '').strip()
        if v and VanBanQuyChe.objects.filter(slug=v).exclude(pk=getattr(self.instance, 'pk', None)).exists():
            raise serializers.ValidationError('Đường dẫn (slug) đã được văn bản khác dùng.')
        return v

    def _luu(self, validated):
        if validated.pop('xoa_file', False) and 'file_dinh_kem' not in validated:
            validated['file_dinh_kem'] = None
        return validated

    def create(self, validated):
        return super().create(self._luu(validated))

    def update(self, instance, validated):
        if not validated.get('slug'):
            validated.pop('slug', None)
        cu = instance.file_dinh_kem.name if instance.file_dinh_kem else ''
        obj = super().update(instance, self._luu(validated))
        moi = obj.file_dinh_kem.name if obj.file_dinh_kem else ''
        if cu and cu != moi:
            from django.core.files.storage import default_storage
            try:
                default_storage.delete(cu)
            except Exception:
                pass
        return obj


class AnhTaiLenSerializer(AnTruongNoiBoMixin, serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = AnhTaiLen
        fields = ['id', 'ten_goc', 'kich_thuoc', 'nguoi_tai_len', 'created_at', 'url']

    def get_url(self, obj):
        return media_url(obj.file)
