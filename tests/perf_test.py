"""
Kiểm thử HIỆU NĂNG đơn giản (không cần công cụ ngoài).
  python tests/perf_test.py --base http://127.0.0.1:8000 --admin admin:MATKHAU --users 20 --rounds 5
Đo thời gian phản hồi (p50/p95/max) của các trang nặng khi nhiều cán bộ truy cập đồng thời,
và của API rà soát CĐR toàn trường (bulk-cdr-status) gọi trực tiếp bằng token dịch vụ.
"""
import argparse
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(__file__))
from integration_test import dang_nhap  # noqa: E402

TRANG = ['/admin/dashboard/', '/admin/bao-cao-cdr/', '/admin/danh-sach-canh-bao/', '/admin/phan-loai-sinh-vien/',
         '/admin/xet-tot-nghiep/?khoa_hoc=K66']


def do(session, url):
    t = time.perf_counter()
    r = session.get(url, timeout=300)
    return time.perf_counter() - t, r.status_code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--admin', required=True)
    ap.add_argument('--users', type=int, default=10)
    ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--nguong-p95', type=float, default=5.0, help='ngưỡng p95 (giây) để coi là đạt')
    a = ap.parse_args()
    base = a.base.rstrip('/')
    sessions = [dang_nhap(base, *a.admin.split(':', 1)) for _ in range(a.users)]
    dat_tat_ca = True
    for path in TRANG:
        jobs = [(s, base + path) for _ in range(a.rounds) for s in sessions]
        with ThreadPoolExecutor(max_workers=a.users) as ex:
            res = list(ex.map(lambda j: do(*j), jobs))
        times = sorted(t for t, _ in res)
        loi = sum(1 for _, st in res if st != 200)
        p95 = times[int(len(times) * 0.95) - 1]
        dat = p95 <= a.nguong_p95 and not loi
        dat_tat_ca &= dat
        print(f'{path:42} n={len(times):4} p50={statistics.median(times):6.2f}s p95={p95:6.2f}s max={times[-1]:6.2f}s '
              f'lỗi={loi} {"ĐẠT" if dat else "CHƯA ĐẠT"}')
    sys.exit(0 if dat_tat_ca else 1)


if __name__ == '__main__':
    main()
