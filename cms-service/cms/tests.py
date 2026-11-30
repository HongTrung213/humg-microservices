"""Kiểm thử CMS: bài chưa xuất bản / văn bản đã ẩn không lộ ra cổng thông tin.
Chạy:  DJANGO_TEST_SQLITE=1 python manage.py test cms"""
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from .models import BaiViet, VanBanQuyChe


def bearer(role):
    t = AccessToken()
    t['user_id'] = 1
    t['role'] = role
    return f'Bearer {t}'


class BanNhapTests(TestCase):
    def setUp(self):
        BaiViet.objects.create(tieu_de='Công khai', noi_dung='a', slug='cong-khai', is_published=True)
        BaiViet.objects.create(tieu_de='Bản nháp', noi_dung='b', slug='ban-nhap', is_published=False)
        VanBanQuyChe.objects.create(tieu_de='Đã ẩn', slug='da-an', is_active=False)
        self.c = APIClient()

    def slugs(self, url, role=None):
        self.c.credentials(**({'HTTP_AUTHORIZATION': bearer(role)} if role else {}))
        data = self.c.get(url).json()
        data = data.get('results', data) if isinstance(data, dict) else data
        return {x['slug'] for x in data}

    def test_khach_va_cong_thong_tin_khong_thay_ban_nhap(self):
        for role in (None, 'service'):
            self.assertEqual(self.slugs('/api/baiviet/', role), {'cong-khai'})
            self.assertEqual(self.slugs('/api/baiviet/?slug=ban-nhap', role), set())
            self.assertEqual(self.slugs('/api/van-ban/?slug=da-an', role), set())

    def test_can_bo_thay_ban_nhap(self):
        self.assertEqual(self.slugs('/api/baiviet/', 'staff'), {'cong-khai', 'ban-nhap'})
