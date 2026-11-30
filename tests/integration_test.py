"""
Kiểm thử TÍCH HỢP trên hệ thống đang chạy (8 service).
  python tests/integration_test.py --base http://127.0.0.1:8000 --admin admin:MATKHAU [--sv MSSV:MATKHAU]
Kiểm tra: đăng nhập, trang quản trị chính, chặn truy cập trực tiếp service, luồng CĐR qua Gateway,
          xuất Excel, yêu cầu hỗ trợ của sinh viên.
"""
import argparse
import re
import sys

import requests

OK, FAIL = '\033[32mOK\033[0m', '\033[31mLỖI\033[0m'
ket_qua = []


def check(ten, dieu_kien, chi_tiet=''):
    ket_qua.append(bool(dieu_kien))
    print(f'  [{OK if dieu_kien else FAIL}] {ten}' + (f' – {chi_tiet}' if chi_tiet and not dieu_kien else ''))


def dang_nhap(base, user, pw):
    s = requests.Session()
    r = s.get(base + '/dang-nhap/', timeout=30)
    tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r.text)
    s.post(base + '/dang-nhap/', data={'mssv': user, 'password': pw, 'csrfmiddlewaretoken': tok.group(1) if tok else ''},
           headers={'Referer': base + '/dang-nhap/'}, timeout=30)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--admin', required=True, help='tài khoản:mật khẩu quản trị')
    ap.add_argument('--sv', help='MSSV:mật khẩu sinh viên (tùy chọn)')
    ap.add_argument('--services', default='http://127.0.0.1:8001,http://127.0.0.1:8003,http://127.0.0.1:8004,http://127.0.0.1:8007')
    a = ap.parse_args()
    base = a.base.rstrip('/')

    print('1. Bảo mật service nội bộ')
    for svc in a.services.split(','):
        for path in ('/api/sinhvien/', '/api/lichsuthi/', '/api/chungchi/', '/api/dashboard/'):
            try:
                r = requests.get(svc + path, timeout=10)
            except requests.RequestException:
                continue
            if r.status_code != 404:
                check(f'Không token: {svc}{path} bị chặn', r.status_code in (401, 403), str(r.status_code))

    print('2. Quản trị')
    admin = dang_nhap(base, *a.admin.split(':', 1))
    for path in ('/admin/dashboard/', '/admin/students/', '/admin/bao-cao-cdr/', '/admin/phan-loai-sinh-vien/',
                 '/admin/danh-sach-canh-bao/', '/admin/xet-tot-nghiep/', '/admin/tieu-chi/', '/admin/dot-thi/',
                 '/admin/yeu-cau/', '/admin/nhat-ky/'):
        r = admin.get(base + path, timeout=120)
        check(f'GET {path}', r.status_code == 200 and 'Traceback' not in r.text, str(r.status_code))
    r = admin.get(base + '/admin/bao-cao/xuat/thong-ke/', timeout=180)
    check('Xuất Excel thống kê CĐR', r.status_code == 200 and r.content[:2] == b'PK', str(r.status_code))
    r = admin.get(base + '/admin/bao-cao-cdr/?nhom_theo=lop', timeout=120)
    m = re.search(r'<strong>(\d+)</strong><span>Sinh viên', r.text)
    check('Báo cáo CĐR có số liệu', bool(m), 'không thấy tổng sinh viên')

    if a.sv:
        print('3. Cổng sinh viên')
        sv = dang_nhap(base, *a.sv.split(':', 1))
        r = sv.get(base + '/dashboard/', timeout=60)
        check('Trang của tôi', r.status_code == 200 and 'Chuẩn đầu ra' in r.text, str(r.status_code))
        check('Sinh viên không vào được quản trị', sv.get(base + '/admin/students/', timeout=30).status_code == 403)
        r = sv.get(base + '/yeu-cau-ho-tro/', timeout=30)
        check('Trang yêu cầu hỗ trợ', r.status_code == 200, str(r.status_code))

    tong, dat = len(ket_qua), sum(ket_qua)
    print(f'\nKết quả: {dat}/{tong} kiểm tra đạt')
    sys.exit(0 if dat == tong else 1)


if __name__ == '__main__':
    main()
