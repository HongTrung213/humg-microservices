# -*- coding: utf-8 -*-
"""
Gửi cảnh báo sớm chuẩn đầu ra (chạy định kỳ: cron / service scheduler trong docker-compose).

- Lấy danh sách SV có nguy cơ từ bộ máy CĐR của Student Service (?nguy_co=true)
  theo tiêu chí cấu hình ở trang "Cảnh báo sớm" (năm thứ, số lần trượt, sắp hết hạn, năm cuối).
- Chỉ chạy khi cấu hình bật "Tự động gửi" (hoặc truyền --force).
- Không gửi lại cho SV đã được cảnh báo trong chu_ky_ngay ngày.

Ví dụ:  python manage.py send_warnings --dry-run
        python manage.py send_warnings --force --muc-do HIGH
"""
import os

import requests
from django.core.management.base import BaseCommand

from notifications.authentication import service_headers
from notifications.warning_utils import create_warnings

STUDENT_API = os.getenv('STUDENT_SERVICE_URL', 'http://127.0.0.1:8001/api/').rstrip('/') + '/'
if not STUDENT_API.endswith('/api/'):
    STUDENT_API = STUDENT_API.rstrip('/') + '/api/'


class Command(BaseCommand):
    help = 'Gửi cảnh báo sớm cho sinh viên có nguy cơ chậm hoàn thành chuẩn đầu ra'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Chỉ liệt kê, không tạo cảnh báo')
        parser.add_argument('--force', action='store_true', help='Chạy kể cả khi cấu hình tắt tự động gửi')
        parser.add_argument('--skip-email', action='store_true', help='Chỉ tạo cảnh báo trên cổng SV, không gửi email')
        parser.add_argument('--muc-do', default='', help='Chỉ gửi mức HIGH / MEDIUM / LOW')
        parser.add_argument('--khoa-id', default='', help='Giới hạn một khoa')
        parser.add_argument('--khoa-hoc', default='', help='Giới hạn một khóa, vd K66')

    def handle(self, *args, **o):
        try:
            cfg = requests.get(STUDENT_API + 'cdr/canh-bao/cau-hinh/', headers=service_headers(), timeout=15).json()
        except (requests.RequestException, ValueError) as exc:
            self.stderr.write(f'Không đọc được cấu hình cảnh báo: {exc}')
            return
        if not cfg.get('tu_dong_gui') and not o['force'] and not o['dry_run']:
            self.stdout.write('Tự động gửi đang TẮT (bật trong trang Cảnh báo sớm hoặc dùng --force).')
            return
        params = {'nguy_co': 'true'}
        for k, opt in (('muc_do', 'muc_do'), ('khoa_id', 'khoa_id'), ('khoa_hoc', 'khoa_hoc')):
            if o[opt]:
                params[k] = o[opt]
        try:
            resp = requests.get(STUDENT_API + 'sinhvien/bulk-cdr-status/', params=params,
                                headers=service_headers(), timeout=120)
            data = resp.json() if resp.status_code == 200 else {}
            rows = data.get('results', [])
        except (requests.RequestException, ValueError) as exc:
            self.stderr.write(f'Lỗi gọi Student Service: {exc}')
            return
        if data.get('canh_bao_nguon'):
            # Thiếu kết quả thi / chứng chỉ thì SV đã đạt cũng bị coi là "chưa thi" -> không gửi cảnh báo sai
            self.stderr.write('Dừng gửi cảnh báo: không lấy được dữ liệu từ ' + ', '.join(data['canh_bao_nguon']))
            return
        self.stdout.write(f'Sinh viên có nguy cơ: {len(rows)}')
        if o['dry_run']:
            for r in rows[:30]:
                self.stdout.write(f"  {r['ma_sv']} {r['ho_ten']} [{r['muc_do']}] {'; '.join(r['ly_do_nguy_co'])}")
            return
        result = create_warnings(rows, cfg.get('tieu_de_email'), cfg.get('noi_dung_email'),
                                 gui_email=not o['skip_email'], dedupe_days=int(cfg.get('chu_ky_ngay') or 7),
                                 nguoi_gui='he-thong', tu_dong=True)
        self.stdout.write(self.style.SUCCESS(
            f"Đã tạo {result['created']} cảnh báo (bỏ qua {result['skipped']} SV vừa được cảnh báo), lượt {result['dot_gui']}"))
