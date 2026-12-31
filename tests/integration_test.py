"""
Kiểm thử TÍCH HỢP trên hệ thống đang chạy (8 service).
  python tests/integration_test.py --admin <tài khoản>:<mật khẩu> [--sv <MSSV>:<mật khẩu>] [--base http://127.0.0.1:8000]
Ví dụ:  python tests/integration_test.py --admin admin:Abc@123 --sv 2121050001:Sv@2026
Kiểm tra: đăng nhập, trang quản trị chính, chặn truy cập trực tiếp service, luồng CĐR qua Gateway,
          xuất Excel, duyệt / nộp chứng chỉ, yêu cầu hỗ trợ, quyền của sinh viên (API, xoá chứng chỉ người khác).
Lưu ý: tài khoản dùng mật khẩu yếu sẽ bị hệ thống bắt đổi mật khẩu – đổi trên web trước khi chạy.
"""
import argparse
import os
import re
import sys
import time

import requests

if os.name == 'nt':
    os.system('')                       # bật màu ANSI trên cửa sổ PowerShell / cmd
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

OK, FAIL = '\033[32mOK\033[0m', '\033[31mLỖI\033[0m'
ket_qua = []


def check(ten, dieu_kien, chi_tiet=''):
    ket_qua.append(bool(dieu_kien))
    print(f'  [{OK if dieu_kien else FAIL}] {ten}' + (f' – {chi_tiet}' if chi_tiet and not dieu_kien else ''))


def cho_gateway(base, giay=90):
    """Đợi Gateway khởi động xong (vừa bật service xong chạy test ngay thì thường chưa lên)."""
    het = time.time() + giay
    while time.time() < het:
        try:
            if requests.get(base + '/dang-nhap/', timeout=5).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(2)
    return False


def dang_nhap(base, user, pw, trang_kiem_tra):
    """Đăng nhập; trả về (session, lý do lỗi). Thành công khi trang kiểm tra trả 200 không chuyển hướng."""
    s = requests.Session()
    r = s.get(base + '/dang-nhap/', timeout=30)
    tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r.text)
    r = s.post(base + '/dang-nhap/', data={'mssv': user, 'password': pw, 'csrfmiddlewaretoken': tok.group(1) if tok else ''},
               headers={'Referer': base + '/dang-nhap/'}, timeout=30)
    if r.status_code == 429:
        return None, 'đang bị tạm khoá do nhập sai nhiều lần – đợi 15 phút'
    r = s.get(base + trang_kiem_tra, timeout=60, allow_redirects=False)
    if r.status_code == 200:
        return s, ''
    if '/doi-mat-khau/' in r.headers.get('Location', ''):
        return None, 'mật khẩu yếu / mật khẩu tạm – đăng nhập trên web để đổi mật khẩu rồi chạy lại'
    return None, 'sai tài khoản / mật khẩu hoặc không đủ quyền'



def tach(tk, ten):
    if ':' not in tk:
        sys.exit(f'Sai cú pháp {ten}: cần dạng tài_khoản:mật_khẩu')
    u, p = tk.split(':', 1)
    if p.upper() == 'MATKHAU' or u.upper() == 'MSSV':
        sys.exit(f'{ten}: hãy thay "{tk}" bằng tài khoản và mật khẩu thật.')
    return u, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--admin', required=True, help='tài khoản:mật khẩu cán bộ quản trị')
    ap.add_argument('--sv', help='MSSV:mật khẩu sinh viên (tùy chọn)')
    ap.add_argument('--services', default='http://127.0.0.1:8001,http://127.0.0.1:8003,http://127.0.0.1:8004,http://127.0.0.1:8007')
    ap.add_argument('--cms', default='http://127.0.0.1:8006')
    a = ap.parse_args()
    base = a.base.rstrip('/')
    admin_tk = tach(a.admin, '--admin')
    sv_tk = tach(a.sv, '--sv') if a.sv else None

    print('0. Đợi Gateway khởi động...')
    if not cho_gateway(base):
        sys.exit(f'Không kết nối được {base} sau 90 giây – kiểm tra 8 cửa sổ service đã chạy chưa.')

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
    admin, ly_do = dang_nhap(base, *admin_tk, '/admin/dashboard/')
    check(f'Đăng nhập quản trị ({admin_tk[0]})', admin, ly_do)
    if admin:
        for path in ('/admin/dashboard/', '/admin/students/', '/admin/bao-cao-cdr/', '/admin/phan-loai-sinh-vien/',
                     '/admin/danh-sach-canh-bao/', '/admin/xet-tot-nghiep/', '/admin/tieu-chi/', '/admin/dot-thi/',
                     '/admin/certificates/', '/admin/yeu-cau/', '/admin/nhat-ky/'):
            r = admin.get(base + path, timeout=120, allow_redirects=False)
            check(f'GET {path}', r.status_code == 200 and 'Traceback' not in r.text, str(r.status_code))
        r = admin.get(base + '/admin/certificates/', timeout=60)
        check('Duyệt chứng chỉ: có bước xác thực (QĐ 1763)', 'hinh_thuc_xac_thuc' in r.text, 'thiếu ô hình thức xác thực')
        r = admin.get(base + '/admin/bao-cao/xuat/thong-ke/', timeout=180)
        check('Xuất Excel thống kê CĐR', r.status_code == 200 and r.content[:2] == b'PK', str(r.status_code))
        r = admin.get(base + '/admin/bao-cao/xuat/xet-tot-nghiep/', timeout=180)
        check('Xuất Excel xét điều kiện CĐR', r.status_code == 200 and r.content[:2] == b'PK', str(r.status_code))
        r = admin.get(base + '/admin/bao-cao-cdr/?nhom_theo=lop', timeout=120)
        m = re.search(r'<strong>([\d.,]+)</strong><span>Sinh viên', r.text)
        check('Báo cáo CĐR có số liệu', bool(m), 'không thấy tổng sinh viên')
        for path in ('/admin/cms/', '/admin/posts/', '/admin/posts/add/', '/admin/van-ban/', '/admin/dang-ky-lop/', '/admin/dot-xet-cdr/', '/admin/xet-tot-nghiep/?moc=TOT_NGHIEP'):
            r = admin.get(base + path, timeout=60, allow_redirects=False)
            check(f'Trang quản trị: GET {path}', r.status_code == 200 and 'Traceback' not in r.text, str(r.status_code))
        r = admin.get(base + '/admin/he-thong/tep/', timeout=120, allow_redirects=False)
        check('Quản trị tệp (chỉ admin hệ thống)', r.status_code in (200, 403) and 'Traceback' not in r.text, str(r.status_code))
        if r.status_code == 200:
            check('Quản trị tệp: đối chiếu đủ các service', 'Chưa đối chiếu được' not in r.text,
                  'có service không trả lời /api/he-thong/tep-tham-chieu/')

    print('2b. Cổng thông tin & tệp')
    for path in ('/tin-tuc/', '/quy-che/'):
        r = requests.get(base + path, timeout=60)
        check(f'GET {path}', r.status_code == 200 and 'Traceback' not in r.text, str(r.status_code))
    r = requests.get(base + '/media/chung_chi/khong-duoc-lo.pdf', timeout=20)
    check('/media/ không lộ minh chứng chứng chỉ', r.status_code == 404, str(r.status_code))
    try:
        r = requests.get(a.cms.rstrip('/') + '/api/thong-ke/', timeout=10)
        check('CMS: thống kê không công khai', r.status_code in (401, 403), str(r.status_code))
        r = requests.get(a.cms.rstrip('/') + '/api/tep/', timeout=10)
        check('CMS: danh sách tệp không công khai', r.status_code in (401, 403), str(r.status_code))
    except requests.RequestException:
        pass

    if sv_tk:
        print('3. Cổng sinh viên')
        sv, ly_do = dang_nhap(base, *sv_tk, '/dashboard/')
        check(f'Đăng nhập sinh viên ({sv_tk[0]})', sv, ly_do)
        if sv:
            r = sv.get(base + '/dashboard/', timeout=60)
            check('Trang của tôi', r.status_code == 200 and 'Chuẩn đầu ra' in r.text, str(r.status_code))
            check('Sinh viên không vào được quản trị',
                  sv.get(base + '/admin/students/', timeout=30, allow_redirects=False).status_code == 403)
            r = sv.get(base + '/nop-chung-chi/', timeout=60)
            so_muc = len(re.findall(r'<option value="\d+" data-nhom=', r.text))
            check('Trang nộp chứng chỉ có danh mục', r.status_code == 200 and so_muc >= 10, f'{r.status_code}, {so_muc} mục')
            r = sv.get(base + '/yeu-cau-ho-tro/', timeout=30)
            check('Trang yêu cầu hỗ trợ', r.status_code == 200, str(r.status_code))
            r = sv.get(base + '/dang-ky-lop-tdnn/', timeout=60)
            check('Trang đăng ký lớp TĐNN của sinh viên', r.status_code == 200 and 'Traceback' not in r.text, str(r.status_code))
            r = sv.get(base + '/api/students/sinhvien/', timeout=30)
            check('Sinh viên không dùng được API chuyển tiếp', r.status_code in (401, 403), str(r.status_code))
            tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', sv.get(base + '/nop-chung-chi/', timeout=30).text)
            r = sv.post(base + '/cert/999999/delete/', data={'csrfmiddlewaretoken': tok.group(1) if tok else ''},
                        headers={'Referer': base + '/nop-chung-chi/'}, timeout=30, allow_redirects=False)
            check('Sinh viên không xoá được chứng chỉ không phải của mình', r.status_code == 403, str(r.status_code))

    tong, dat = len(ket_qua), sum(ket_qua)
    print(f'\nKết quả: {dat}/{tong} kiểm tra đạt')
    sys.exit(0 if dat == tong else 1)


if __name__ == '__main__':
    main()
