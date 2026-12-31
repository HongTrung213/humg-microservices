"""Tiện ích dùng chung của CMS: bỏ dấu tiếng Việt để tìm kiếm, chuyển HTML sang chữ."""
import re
import unicodedata
from html import unescape


def bo_dau(text):
    """'Quy chế Đào tạo' -> 'quy che dao tao' (tìm kiếm không phân biệt dấu, hoa thường)."""
    s = (text or '').replace('đ', 'd').replace('Đ', 'D')
    s = unicodedata.normalize('NFD', s)
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', s).strip().lower()


def html_sang_chu(html):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', html or ''))).strip()


def chuoi_tim_kiem(*phan):
    return bo_dau(' '.join(html_sang_chu(p) for p in phan if p))[:20000]
