"""
BỘ DỮ LIỆU DEMO cho phần mềm quản lý chuẩn đầu ra (toàn bộ là dữ liệu GIẢ, không dùng thông tin sinh viên thật).

Chạy ở thư mục api-gateway, khi cả 8 service đang chạy:

    python manage.py du_lieu_demo            # nạp dữ liệu demo (chạy lại: không tạo trùng)
    python manage.py du_lieu_demo --xoa      # xoá toàn bộ dữ liệu demo đã nạp

Tạo: ~350 sinh viên (6 khóa, 9 khoa), 8 đợt thi (TĐNN, TATC, CĐR CNTT, CĐR Ngoại ngữ) nạp bằng chính chức năng
nhập file, chứng chỉ đã công nhận, lớp bồi dưỡng, đợt đăng ký nhóm TATC, thông báo, cảnh báo, yêu cầu hỗ trợ, ý kiến
tư vấn, đợt rà soát giao ĐA/KL, tin tức + ảnh trang chủ, và tài khoản demo cho từng vai trò (mật khẩu chung PASSWORD).

Các file Excel đã dùng được ghi ra scripts/demo/file_mau/. File "0_NHAP_TRUC_TIEP_..." là kết quả CĐR Ngoại ngữ
đợt I năm học 2026-2027 CHƯA nạp, để nhập trực tiếp khi demo.

Nhận diện dữ liệu demo: MSSV có chữ số thứ 3 là 9 (MSSV thật của Trường có số 2 ở vị trí này), mã đợt / mã lớp /
số hiệu chứng chỉ bắt đầu bằng DEMO, tài khoản bắt đầu bằng demo_. Mọi bản ghi tạo ra được lưu id vào
api-gateway/.du_lieu_demo.json để lệnh --xoa xoá đúng.
"""
import io
import json
import os
import random
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side

from gateway.views import (CERT_SERVICE, CMS_SERVICE, EXAM_SERVICE, NOTIFICATION_SERVICE, STUDENT_SERVICE,
                           TRAINING_SERVICE, _mint_user_token, _svc_headers)
from gateway import cau_hoi_mau
from users.models import UserProfile

PASSWORD = 'Cfi#Humg2026'
DEMO_DIR = Path(settings.BASE_DIR).parent / 'scripts' / 'demo'
# Danh sách bản ghi đã tạo: nằm cạnh CSDL demo khi chạy bằng scripts/demo/chay_demo.ps1 (DEMO_DB_DIR)
MANIFEST = (Path(os.environ['DEMO_DB_DIR']) / 'du_lieu_demo.json' if os.getenv('DEMO_DB_DIR')
            else Path(settings.BASE_DIR) / '.du_lieu_demo.json')
DANGKY = TRAINING_SERVICE + 'dangky/'

HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ', 'Đặng', 'Bùi', 'Đỗ', 'Ngô', 'Dương', 'Lý', 'Phan', 'Trịnh', 'Đinh']
DEM_NAM = ['Văn', 'Đức', 'Minh', 'Quang', 'Hoàng', 'Tuấn', 'Thành', 'Mạnh', 'Hữu', 'Ngọc', 'Gia', 'Trung']
DEM_NU = ['Thị', 'Thu', 'Minh', 'Ngọc', 'Phương', 'Thanh', 'Khánh', 'Hồng', 'Mai', 'Bảo', 'Thùy', 'Lan']
TEN_NAM = ['An', 'Bình', 'Cường', 'Dũng', 'Đạt', 'Hiếu', 'Huy', 'Hùng', 'Khải', 'Khánh', 'Long', 'Minh', 'Nam',
           'Phong', 'Quân', 'Sơn', 'Thắng', 'Trung', 'Tuấn', 'Việt', 'Vinh', 'Kiên', 'Duy', 'Tùng']
TEN_NU = ['Anh', 'Chi', 'Dung', 'Giang', 'Hà', 'Hằng', 'Hương', 'Lan', 'Linh', 'Mai', 'My', 'Ngân', 'Nhung',
          'Oanh', 'Phương', 'Quỳnh', 'Thảo', 'Trang', 'Uyên', 'Vân', 'Yến', 'Nga', 'Hoa', 'Thư']
# (mã khoa trong MSSV, tên ngành đúng danh mục ngành của Trường, mã lớp)
NGANH = [('105', 'Công nghệ thông tin', 'DCCNTT'), ('105', 'Khoa học dữ liệu', 'DCKHDL'),
         ('104', 'Kỹ thuật mỏ', 'DCMOKT'), ('101', 'Kỹ thuật dầu khí', 'DCDKKT'),
         ('102', 'Kỹ thuật địa chất', 'DCDCKT'), ('103', 'Kỹ thuật trắc địa - bản đồ', 'DCTDBD'),
         ('106', 'Kỹ thuật điện', 'DCKTDI'), ('107', 'Kỹ thuật xây dựng', 'DCKTXD'),
         ('108', 'Kỹ thuật môi trường', 'DCMTKT'), ('401', 'Kế toán', 'DCKETO'), ('401', 'Quản trị kinh doanh', 'DCQTKD')]
SO_SV = [(2021, 22), (2022, 44), (2023, 84), (2024, 56), (2025, 54), (2026, 72)]   # năm nhập học -> số SV
NAM_CUOI = 2023   # khóa 68: năm cuối của năm học 2026-2027 (xét giao đồ án / khóa luận)
# Sinh viên "có câu chuyện" dùng khi demo (có tài khoản đăng nhập)
NHAN_VAT = [
    dict(ma_sv='2391050001', ho='Nguyễn Minh', ten='Anh', gt='Nữ', nganh=0, lop='DCCNTT68A', nam=2023),
    dict(ma_sv='2391040012', ho='Trần Đức', ten='Huy', gt='Nam', nganh=2, lop='DCMOKT68A', nam=2023),
    dict(ma_sv='2694010007', ho='Lê Thu', ten='Trang', gt='Nữ', nganh=9, lop='DCKETO71A', nam=2026),
    dict(ma_sv='2591060021', ho='Phạm Quang', ten='Khải', gt='Nam', nganh=6, lop='DCKTDI70A', nam=2025),
]
CA = [('Ca 1', '7h30-9h30'), ('Ca 2', '9h30-11h30'), ('Ca 3', '13h30-15h30'), ('Ca 4', '15h30-17h30')]
LA_MA = {1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V'}


class Loi(Exception):
    pass


def _so_tham_chieu():
    """Số tham chiếu giao dịch trong sao kê mẫu: ngẫu nhiên mỗi lần nạp. Giao dịch đã xác nhận ở lần nạp trước vẫn được lưu
    (xoá đăng ký không xoá giao dịch), nên nếu dùng lại số cũ thì file mới sẽ bị báo "đã ghi nhận"."""
    return f'FT27{secrets.randbelow(9 * 10**8) + 10**8}'


class Command(BaseCommand):
    help = 'Nạp (hoặc xoá với --xoa) bộ dữ liệu demo giống thật cho phần mềm CĐR.'

    def add_arguments(self, parser):
        parser.add_argument('--xoa', action='store_true', help='Xoá toàn bộ dữ liệu demo đã nạp')

    # ------------------------------------------------------------------ tiện ích HTTP
    def _req(self, method, url, ok=(200, 201, 204), headers=None, **kw):
        kw.setdefault('timeout', 120)
        r = requests.request(method, url, headers=headers or _svc_headers(), **kw)
        if r.status_code not in ok:
            raise Loi(f'{method} {url} -> {r.status_code}: {r.text[:300]}')
        try:
            return r.json() if r.content else {}
        except ValueError:
            return {}

    def get(self, url, **params):
        d = self._req('GET', url, params=params or None)
        return d.get('results', d) if isinstance(d, dict) and 'results' in d else d

    def post(self, url, data=None, files=None, json_body=None, ok=(200, 201)):
        return self._req('POST', url, ok=ok, data=data, files=files, json=json_body)

    def ghi(self, nhom, *ids):
        self.mf.setdefault(nhom, [])
        for i in ids:
            if i is not None and i not in self.mf[nhom]:
                self.mf[nhom].append(i)

    def luu_manifest(self):
        MANIFEST.write_text(json.dumps(self.mf, ensure_ascii=False, indent=1), encoding='utf-8')

    def lam_moi(self):
        """Bộ xét CĐR bỏ dữ liệu lưu tạm; trang web (api-gateway) cần chạy lại vì lưu tạm nằm trong tiến trình của nó."""
        try:
            requests.post(STUDENT_SERVICE + 'cdr/lam-moi/', headers=_svc_headers(), timeout=5)
        except requests.RequestException:
            pass
        self.stdout.write(self.style.WARNING(
            'Lưu ý: nếu api-gateway đang chạy, hãy tắt (Ctrl+C) rồi chạy lại api-gateway để trang web thấy ngay dữ liệu mới '
            '(hoặc đợi khoảng 2 phút).'))

    def buoc(self, text):
        self.stdout.write(self.style.MIGRATE_HEADING(f'▶ {text}'))

    def ok(self, text):
        self.stdout.write(f'   {text}')

    # ------------------------------------------------------------------ chạy
    def handle(self, *args, **o):
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        self.mf = json.loads(MANIFEST.read_text(encoding='utf-8')) if MANIFEST.exists() else {}
        try:
            self._kiem_tra_service()
            if o['xoa']:
                self.xoa()
            else:
                self.nap()
        except Loi as e:
            self.luu_manifest()
            raise CommandError(str(e))
        except requests.ConnectionError as e:
            self.luu_manifest()
            raise CommandError(f'Không kết nối được service: {e}. Hãy chạy đủ 8 service rồi thử lại.')

    def _kiem_tra_service(self):
        ten = {'student': STUDENT_SERVICE + 'khoa/', 'exam': EXAM_SERVICE + 'dotthi/', 'certificate': CERT_SERVICE + 'danhmuc/',
               'training': TRAINING_SERVICE + 'lop/', 'notification': NOTIFICATION_SERVICE + 'thongbao/', 'cms': CMS_SERVICE + 'slider/'}
        thieu = []
        for t, url in ten.items():
            try:
                requests.get(url, headers=_svc_headers(), timeout=5)
            except requests.RequestException:
                thieu.append(t)
        if thieu:
            raise CommandError('Chưa chạy service: ' + ', '.join(thieu) + '. Hãy chạy đủ 8 service rồi thử lại.')

    # ================================================================== NẠP
    def nap(self):
        self.rnd = random.Random(2026)
        self.file_dir = DEMO_DIR / 'file_mau'
        self.file_dir.mkdir(parents=True, exist_ok=True)
        if self.mf.get('da_nap'):
            self.stdout.write(self.style.WARNING('Dữ liệu demo đã được nạp. Muốn nạp lại: python manage.py du_lieu_demo --xoa rồi chạy lại.'))
            return
        self.buoc('Kiểm tra khoa, ngành')
        self.khoa_nganh()
        self.buoc('Sinh viên (nhập file danh sách sinh viên)')
        self.sinh_vien()
        self.buoc('Đợt thi, lịch thi, kết quả (nhập file như cán bộ Trung tâm)')
        self.dot_thi()
        self.buoc('Chứng chỉ đã công nhận')
        self.chung_chi()
        self.buoc('Lớp bồi dưỡng và đợt đăng ký nhóm TATC')
        self.lop_va_dang_ky()
        self.buoc('Đăng ký lớp bồi dưỡng chuẩn đầu ra (chờ đối soát, chờ xếp lớp)')
        self.boi_duong_cdr()
        self.buoc('Thông báo, cảnh báo, yêu cầu hỗ trợ, tư vấn')
        self.thong_bao()
        self.buoc('Tài khoản demo')
        self.tai_khoan()
        self.buoc('Đợt rà soát giao đồ án / khóa luận, danh sách gửi Phòng Đào tạo')
        self.dot_xet()
        self.buoc('Tin tức và ảnh trang chủ')
        self.cms()
        self.buoc('Đăng ký kiểm tra chuẩn đầu ra (thay form MS Forms): 2 đợt đang mở, lệ phí, sao kê mẫu')
        self.dang_ky_thi()
        self.buoc('Ngày nghỉ chung, đề xuất bảo lưu của sinh viên, danh mục khóa học – học kỳ')
        self.ngay_nghi_de_xuat()
        self.mf['da_nap'] = datetime.now().isoformat(timespec='seconds')
        self.luu_manifest()
        self.lam_moi()
        self.stdout.write(self.style.SUCCESS(
            f'\nĐã nạp dữ liệu demo. Đăng nhập bằng các tài khoản demo, mật khẩu chung: {PASSWORD}\n'
            f'File Excel dùng khi demo: {self.file_dir}'))
        for u, vt in self.tk_list:
            self.stdout.write(f'   {u:<14} {vt}')

    # ------------------------------------------------------------------ khoa, ngành
    def khoa_nganh(self):
        khoas = self.get(STUDENT_SERVICE + 'khoa/')
        self.khoa = {k['ma_khoa']: k for k in khoas}
        can = {m for m, _, _ in NGANH}
        if not can <= set(self.khoa):
            raise Loi('Chưa có danh mục khoa của Trường. Ở thư mục student-service chạy: '
                      'python manage.py seed_khoa_nganh_humg  rồi chạy lại lệnh này.')
        self.ok(f'{len(khoas)} khoa sẵn có')

    # ------------------------------------------------------------------ sinh viên
    def _ten(self, gt):
        rnd = self.rnd
        dem = DEM_NAM if gt == 'Nam' else DEM_NU
        return f'{rnd.choice(HO)} {rnd.choice(dem)}', rnd.choice(TEN_NAM if gt == 'Nam' else TEN_NU)

    def sinh_vien(self):
        rnd = self.rnd
        ds, dung = [], set()
        for nv in NHAN_VAT:
            m, ten_ng, _ = NGANH[nv['nganh']]
            ds.append(dict(ma_sv=nv['ma_sv'], ho=nv['ho'], ten=nv['ten'], gt=nv['gt'], lop=nv['lop'], nganh=ten_ng,
                           nam=nv['nam'], chuong_trinh='Đại trà',
                           ngay_sinh=date(nv['nam'] - 18, rnd.randint(1, 12), rnd.randint(1, 28))))
            dung.add(nv['ma_sv'])
        so_thu_tu = {}
        for nam, n in SO_SV:
            for i in range(n):
                m, ten_ng, ma_lop = NGANH[i % len(NGANH)] if i < len(NGANH) * 2 else rnd.choice(NGANH)
                so_thu_tu[(nam, m)] = so_thu_tu.get((nam, m), 20) + rnd.randint(1, 9)
                ma_sv = f'{str(nam)[-2:]}9{m}{so_thu_tu[(nam, m)]:04d}'
                if ma_sv in dung:
                    continue
                dung.add(ma_sv)
                gt = 'Nữ' if rnd.random() < (0.55 if m in ('401', '108') else 0.3) else 'Nam'
                ho, ten = self._ten(gt)
                ds.append(dict(ma_sv=ma_sv, ho=ho, ten=ten, gt=gt, lop=f'{ma_lop}{nam - 1955}{"AB"[i % 2]}', nganh=ten_ng,
                               nam=nam, chuong_trinh='Chất lượng cao' if rnd.random() < 0.1 else 'Đại trà',
                               ngay_sinh=date(nam - 18, rnd.randint(1, 12), rnd.randint(1, 28))))
        wb = Workbook()
        ws = wb.active
        ws.title = 'DanhSach'
        ws.append(['STT', 'MSSV', 'Họ đệm', 'Tên', 'Ngày sinh', 'Giới tính', 'Lớp', 'Ngành', 'Email', 'SĐT',
                   'Chương trình', 'Hệ đào tạo', 'Miễn CĐR'])
        for i, s in enumerate(ds, 1):
            ws.append([i, s['ma_sv'], s['ho'], s['ten'], s['ngay_sinh'].strftime('%d/%m/%Y'), s['gt'], s['lop'], s['nganh'],
                       f"{s['ma_sv']}@student.humg.edu.vn", '', s['chuong_trinh'], 'Chính quy', ''])
        data = self._luu_file(wb, 'da_nap_01_Danh_sach_sinh_vien.xlsx')
        r = self.post(STUDENT_SERVICE + 'import-students/', files={'file': ('Danh_sach_sinh_vien.xlsx', data)})
        tat_ca = self.get(STUDENT_SERVICE + 'sinhvien/')
        ma = {s['ma_sv'] for s in ds}
        self.sv = {x['ma_sv']: x for x in tat_ca if x['ma_sv'] in ma}
        for s in ds:
            if s['ma_sv'] in self.sv:
                self.sv[s['ma_sv']].update(_nam=s['nam'], _ho=s['ho'], _ten=s['ten'])
        self.ghi('sinh_vien', *[x['id'] for x in self.sv.values()])
        self.luu_manifest()
        self.ok(f"{r.get('created', 0)} sinh viên mới, {r.get('updated', 0)} cập nhật · tổng {len(self.sv)} sinh viên demo")

    def khoa_sv(self, nam):
        return [s for s in self.sv.values() if s.get('_nam') == nam]

    # ------------------------------------------------------------------ file Excel giống mẫu của Trung tâm
    def _luu_file(self, wb, ten):
        buf = io.BytesIO()
        wb.save(buf)
        (self.file_dir / ten).write_bytes(buf.getvalue())
        return buf.getvalue()

    def _tieu_de(self, ws, dong, so_cot):
        thin = Side(style='thin', color='999999')
        for r, (text, cao) in enumerate(dong, 1):
            ws.cell(row=r, column=1, value=text).font = Font(bold=True, size=12 if r > 1 else 11)
            if text:
                ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=so_cot)
                ws.cell(row=r, column=1).alignment = Alignment(horizontal='center', wrap_text=True)
                ws.row_dimensions[r].height = cao
        return thin

    def _ke(self, ws, r0, so_cot, thin):
        for row in ws.iter_rows(min_row=r0, max_row=ws.max_row, max_col=so_cot):
            for c in row:
                c.border = Border(top=thin, bottom=thin, left=thin, right=thin)

    def file_lich(self, ten_dot, mon, rows, vd=False):
        """Danh sách thi: CNTT 1 tầng tiêu đề; Ngoại ngữ 2 tầng (thi máy + vấn đáp) như file thật."""
        wb = Workbook()
        ws = wb.active
        ws.title = 'ds thi' if mon == 'CNTT' else 'cdrNN'
        tieu = (f'DANH SÁCH THÍ SINH ĐĂNG KÝ DỰ KIỂM TRA CHUẨN ĐẦU RA {"CNTT" if mon == "CNTT" else "NGOẠI NGỮ"} '
                f'{ten_dot.upper()}\n(hình thức kiểm tra: trực tiếp)')
        ghi_chu = ('- Yêu cầu thí sinh mang theo đầy đủ Thẻ sinh viên và CCCD, có mặt tại phòng thi trước giờ thi 30 phút.\n'
                   '- Thí sinh TÌM KIẾM thông tin dự thi theo MÃ SINH VIÊN để có kết quả chính xác nhất.')
        if not vd:
            thin = self._tieu_de(ws, [(tieu, 36), (ghi_chu, 48)], 9)
            ws.append(['STT', 'Mã sinh viên', 'Họ đệm', 'Tên', 'Ngày thi', 'Ca ', 'Thời gian', 'Phòng thi', 'Ghi chú/Đợt BL'])
            for i, r in enumerate(rows, 1):
                ws.append([i, r['ma_sv'], r['ho'] + ' ', r['ten'], r['ngay'], r['ca'], r['gio'], r['phong'], r.get('ghi_chu', '')])
            self._ke(ws, 3, 9, thin)
        else:
            thin = self._tieu_de(ws, [(tieu, 36), (ghi_chu, 48)], 13)
            ws.append(['STT', 'MSV', 'Họ đệm', 'Tên', 'Đợt bảo lưu', 'Phần bảo lưu', 'GHI CHÚ',
                       'LỊCH THI TRÊN MÁY TÍNH (Nghe+Đọc+Viết)', None, None, 'LỊCH THI VẤN ĐÁP (tập trung tại tầng 4, nhà C)', None, None])
            ws.merge_cells('H3:J3')
            ws.merge_cells('K3:M3')
            ws.append([None] * 7 + ['NGÀY KT', 'CA KT', 'PHÒNG THI', 'NGÀY KT', 'CA KT', 'Phòng tập trung'])
            for i, r in enumerate(rows, 1):
                ws.append([i, r['ma_sv'], r['ho'] + ' ', r['ten'], '', '', r.get('ghi_chu', ''), r['ngay'], r['ca'], r['phong'],
                           r['ngay2'], r['ca2'], r['phong2']])
            self._ke(ws, 3, 13, thin)
        for col, w in zip('ABCDEFGHIJKLM', (6, 14, 20, 9, 12, 8, 12, 12, 8, 12, 12, 8, 14)):
            ws.column_dimensions[col].width = w
        return wb

    def file_kq(self, hoi_dong, tieu, mon, rows):
        """Kết quả: NN / TĐNN (Nghe, Đọc, Viết, Nói), CNTT (Trắc nghiệm, Thực hành)."""
        wb = Workbook()
        ws = wb.active
        ws.title = 'PA mới-in' if mon == 'CNTT' else 'KQ-print'
        so_cot = 9 if mon == 'CNTT' else 12
        thin = self._tieu_de(ws, [('TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT', 18), (hoi_dong, 34), (None, 10), (tieu, 34), (None, 10)], so_cot)
        if mon == 'CNTT':
            ws.append(['STT', 'Mã sinh viên', 'Họ và tên', 'Trắc nghiệm', 'Thực hành', 'Điểm đánh giá', 'Xếp loại', 'Ghi chú', 'Bảo lưu'])
            for i, r in enumerate(rows, 1):
                ws.append([i, r['ma_sv'], f"{r['ho']}  {r['ten']}", r['d1'], r['d2'], r['tong'], r['xl'], r.get('ghi_chu', ' '), None])
        else:
            ws.append(['STT', 'Mã sinh viên', 'Họ và tên', None, 'Nghe', 'Đọc', 'Viết ', 'Nói', 'Điểm đánh giá', 'Xếp loại', 'Ghi chú',
                       'Khóa' if mon == 'TDNN' else 'Bảo lưu'])
            for i, r in enumerate(rows, 1):
                ws.append([i, r['ma_sv'], r['ho'] + ' ', r['ten'], r['d1'], r['d2'], r['d3'], r['d4'], r['tong'], r['xl'],
                           r.get('ghi_chu'), r.get('khoa', '')])
        self._ke(ws, 6, so_cot, thin)
        for col, w in zip('ABCDEFGHIJKL', (6, 14, 22, 9, 9, 9, 9, 9, 12, 30, 12, 9)):
            ws.column_dimensions[col].width = w
        return wb

    def file_tatc(self, rows):
        wb = Workbook()
        ws = wb.active
        ws.title = 'TH KQ LỚP HỌC'
        thin = self._tieu_de(ws, [('TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT', 18), ('TRUNG TÂM NGOẠI NGỮ - TIN HỌC HUMG', 18),
                                  ('KẾT QUẢ HỌC TIẾNG ANH TĂNG CƯỜNG ĐỢT 11/2026', 22)], 11)
        ws.append([])
        ws.append(['STT', 'Mã SV', 'Họ và Tên', None, 'Khóa', 'Chuyên\ncần', 'Kết quả kiểm tra', 'Nhóm', 'Ghi chú', 'GV'])
        for i, r in enumerate(rows, 1):
            ws.append([i, r['ma_sv'], r['ho'], r['ten'], r['khoa'], r['cc'], r['tong'], r['nhom'], r['kl'], r['gv']])
        self._ke(ws, 5, 10, thin)
        return wb

    # ------------------------------------------------------------------ đợt thi
    def _tao_dot(self, ma, loai, so, nam_hoc, bd, kt, ten_mon):
        ten = f'Đợt {LA_MA[so]} năm học {nam_hoc} – {ten_mon}'
        for d in self.get(EXAM_SERVICE + 'dotthi/'):
            if d['ma_dot'] == ma:
                self.ghi('dot_thi', d['id'])
                return d
        d = self.post(EXAM_SERVICE + 'dotthi/', json_body={'ma_dot': ma, 'ten_dot': ten, 'loai': loai, 'so_dot': so,
                                                          'nam_hoc': nam_hoc, 'ngay_bat_dau': bd, 'ngay_ket_thuc': kt})
        self.ghi('dot_thi', d['id'])
        self.luu_manifest()
        return d

    def _nhap(self, dot, kind, wb_bytes, ten_file, loai=None):
        url = EXAM_SERVICE + ('import-exam-schedule/' if kind == 'lich' else 'import-exam-scores/')
        data = {'dot_thi_id': dot['id']}
        if loai:
            data['loai'] = loai
        r = self.post(url, data=data, files={'file': (ten_file, wb_bytes)})
        return r.get('created', 0) + r.get('updated', 0)

    def _qd(self, dot, so, ngay):
        self._req('PATCH', EXAM_SERVICE + f"dotthi/{dot['id']}/", json={'so_qd_cong_nhan': so, 'ngay_qd_cong_nhan': ngay})

    def _lich_rows(self, sv_list, ngay, phongs, ngay2=None):
        rows = []
        per = 30
        for i, s in enumerate(sv_list):
            ca, gio = CA[(i // per) % 4]
            phong = phongs[(i // 10) % len(phongs)] if False else phongs[i % len(phongs)]
            r = dict(ma_sv=s['ma_sv'], ho=s['_ho'], ten=s['_ten'], ngay=ngay, ca=ca, gio=gio, phong=phong)
            if ngay2:
                r.update(ngay2=ngay2, ca2=CA[(i // per) % 2][0], phong2='C4-Tầng 4')
            rows.append(r)
        rows.sort(key=lambda r: (r['ca'], r['phong'], r['ten']))
        return rows

    def _diem_nn(self, muc):
        """Điểm 4 kỹ năng (thang 0–30 mỗi kỹ năng) có tổng xấp xỉ mức muốn."""
        rnd = self.rnd
        while True:
            parts = [max(0, min(30, round(muc / 4 + rnd.uniform(-6, 6)))) for _ in range(4)]
            if abs(sum(parts) - muc) <= 3:
                return parts

    def _xl_nn(self, tong):
        return 'Đạt (Bậc 3)' if tong >= 90 else ('Đạt (Bậc 2)' if tong >= 76 else 'Không đạt')

    def _kq_nn(self, s, muc=None, vang=False):
        if vang:
            return dict(ma_sv=s['ma_sv'], ho=s['_ho'], ten=s['_ten'], d1=0, d2=0, d3=0, d4=0, tong=0, xl=' ', ghi_chu='Vắng thi')
        muc = muc if muc is not None else max(40, min(112, round(self.rnd.gauss(84, 12))))
        p = self._diem_nn(muc)
        tong = sum(p)
        return dict(ma_sv=s['ma_sv'], ho=s['_ho'], ten=s['_ten'], d1=p[0], d2=p[1], d3=p[2], d4=p[3], tong=tong, xl=self._xl_nn(tong))

    def _kq_cntt(self, s, muc=None, vang=False):
        if vang:
            return dict(ma_sv=s['ma_sv'], ho=s['_ho'], ten=s['_ten'], d1=0, d2=0, tong=0, xl='Không đạt', ghi_chu='Vắng thi')
        muc = muc if muc is not None else max(18, min(96, round(self.rnd.gauss(62, 15))))
        tn = max(0, min(50, round(muc / 2 + self.rnd.uniform(-7, 7))))
        th = max(0, min(50, muc - tn))
        tong = tn + th
        return dict(ma_sv=s['ma_sv'], ho=s['_ho'], ten=s['_ten'], d1=tn, d2=th, tong=tong, xl='Đạt' if tong >= 50 else 'Không đạt')

    def dot_thi(self):
        rnd = self.rnd
        sv = self.sv
        k66, k67, k68, k69, k70, k71 = (self.khoa_sv(n) for n in (2021, 2022, 2023, 2024, 2025, 2026))
        anh, huy, trang = sv['2391050001'], sv['2391040012'], sv['2694010007']
        self.dat_th, self.dat_nn = set(), set()

        # 1. TĐNN đợt I 2026-2027 (khóa 71)
        d = self._tao_dot('DEMO-TDNN-I-2627', 'TDNN', 1, '2026-2027', '2026-09-10', '2026-09-12', 'Trình độ ngoại ngữ')
        rows, khong_dat = [], []
        for s in k71:
            vang = s is not trang and rnd.random() < 0.04
            muc = 38 if s is trang else max(20, min(98, round(rnd.gauss(60, 14))))
            r = self._kq_nn(s, muc, vang)
            r['khoa'] = 'K71'
            r['xl'] = ' ' if vang else ('Đủ điều kiện học TA chính khóa' if r['tong'] >= 50 else 'Không đủ điều kiện học TA chính khóa')
            if vang or r['tong'] < 50:
                khong_dat.append(s)
            rows.append(r)
        wb = self.file_kq('HỘI ĐỒNG KIỂM TRA TRÌNH ĐỘ NGOẠI NGỮ ĐỢT I NĂM HỌC 2026-2027',
                          'KẾT QUẢ KIỂM TRA TRÌNH ĐỘ NGOẠI NGỮ ĐỢT I NĂM HỌC 2026-2027', 'TDNN', rows)
        n = self._nhap(d, 'diem', self._luu_file(wb, 'da_nap_02_KQ_TDNN_Dot_I_2026-2027.xlsx'), 'KQ_TDNN.xlsx', 'tdnn')
        self.ok(f"{d['ma_dot']}: {n} kết quả TĐNN ({len(rows) - len(khong_dat)} đủ điều kiện)")

        # 2. TATC đợt 11/2026 (những bạn chưa đủ điều kiện)
        d = self._tao_dot('DEMO-TATC-1126', 'TATC', 2, '2026-2027', '2026-10-15', '2026-11-28', 'Kết quả học Tiếng Anh tăng cường (TATC)')
        gv = ['Vũ Thu Hà', 'Lê Vân Anh', 'Nguyễn Thị Hằng', 'Đặng Thanh Mai']
        rows = []
        for i, s in enumerate(khong_dat):
            cc = 'Đạt' if (s is trang or rnd.random() < 0.88) else 'Không đạt'
            tong = 74 if s is trang else round(max(20, min(95, rnd.gauss(66, 13))) * 4) / 4
            du = cc == 'Đạt' and tong >= 50
            rows.append(dict(ma_sv=s['ma_sv'], ho=s['_ho'], ten=s['_ten'], khoa='K71', cc=cc, tong=tong,
                             nhom=f'2026.11.{15 + i % 3:02d}', gv=gv[i % len(gv)],
                             kl='Đủ điều kiện học tiếng Anh chính khóa' if du else 'Không đủ điều kiện học tiếng Anh chính khóa'))
        n = self._nhap(d, 'diem', self._luu_file(self.file_tatc(rows), 'da_nap_03_KQ_hoc_TATC_dot_11-2026.xlsx'), 'KQ_TATC.xlsx', 'tatc')
        self.ok(f"{d['ma_dot']}: {n} kết quả học TATC")

        # 3. CĐR CNTT đợt III 2025-2026 (khóa 66–68)
        d = self._tao_dot('DEMO-CNTT-III-2526', 'CDR_TH', 3, '2025-2026', '2026-06-20', '2026-06-21', 'Chuẩn đầu ra Công nghệ thông tin')
        ung = [s for s in k66 + k67 + k68 if s is not anh and rnd.random() < 0.72]
        if huy not in ung:
            ung.append(huy)
        rows_l = self._lich_rows(ung, '20/06/2026', ['C401', 'C402', 'C403', 'C404'])
        self._nhap(d, 'lich', self._luu_file(self.file_lich(f'Đợt III năm học 2025-2026', 'CNTT', rows_l),
                                              'da_nap_04_DS_thi_CDR_CNTT_Dot_III_2025-2026.xlsx'), 'DS_thi.xlsx')
        rows = []
        for s in ung:
            r = self._kq_cntt(s, 64 if s is huy else None, vang=(s is not huy and rnd.random() < 0.05))
            rows.append(r)
            if r['tong'] >= 50:
                self.dat_th.add(s['ma_sv'])
        n = self._nhap(d, 'diem', self._luu_file(self.file_kq('HỘI ĐỒNG KIỂM TRA CHUẨN ĐẦU RA CÔNG NGHỆ THÔNG TIN NĂM HỌC 2025-2026',
                                                              'KẾT QUẢ KIỂM TRA CHUẨN ĐẦU RA CÔNG NGHỆ THÔNG TIN ĐỢT III NĂM HỌC 2025-2026', 'CNTT', rows),
                                                 'da_nap_05_KQ_CDR_CNTT_Dot_III_2025-2026.xlsx'), 'KQ_CNTT.xlsx', 'cntt')
        self._qd(d, '1452/QĐ-MĐC', '2026-07-02')
        self.ok(f"{d['ma_dot']}: lịch + {n} kết quả, QĐ công nhận")

        # 4. CĐR CNTT đợt II 2026-2027 (chưa đạt + khóa 68)
        d = self._tao_dot('DEMO-CNTT-II-2627', 'CDR_TH', 2, '2026-2027', '2026-11-14', '2026-11-15', 'Chuẩn đầu ra Công nghệ thông tin')
        ung = [s for s in k66 + k67 + k68 if s['ma_sv'] not in self.dat_th and rnd.random() < 0.7] + \
              [s for s in k69 if rnd.random() < 0.3]
        if anh not in ung:
            ung.insert(0, anh)
        rows_l = self._lich_rows(ung, '14/11/2026', ['C401', 'C402', 'C403'])
        self._nhap(d, 'lich', self._luu_file(self.file_lich('Đợt II năm học 2026-2027', 'CNTT', rows_l),
                                              'da_nap_06_DS_thi_CDR_CNTT_Dot_II_2026-2027.xlsx'), 'DS_thi.xlsx')
        rows = []
        self.kq_th_ii = {}                         # kết quả đợt này: dùng để chọn ca đăng ký bảo lưu ở đợt IV
        for s in ung:
            r = self._kq_cntt(s, 82 if s is anh else None, vang=(s is not anh and rnd.random() < 0.05))
            rows.append(r)
            self.kq_th_ii[s['ma_sv']] = r
            if r['tong'] >= 50:
                self.dat_th.add(s['ma_sv'])
        n = self._nhap(d, 'diem', self._luu_file(self.file_kq('HỘI ĐỒNG KIỂM TRA CHUẨN ĐẦU RA CÔNG NGHỆ THÔNG TIN NĂM HỌC 2026-2027',
                                                              'KẾT QUẢ KIỂM TRA CHUẨN ĐẦU RA CÔNG NGHỆ THÔNG TIN ĐỢT II NĂM HỌC 2026-2027', 'CNTT', rows),
                                                 'da_nap_07_KQ_CDR_CNTT_Dot_II_2026-2027.xlsx'), 'KQ_CNTT.xlsx', 'cntt')
        self._qd(d, '2318/QĐ-MĐC', '2026-11-26')
        self.ok(f"{d['ma_dot']}: lịch + {n} kết quả, QĐ công nhận")

        # 5. CĐR CNTT đợt III 2026-2027 – sắp thi (chỉ có lịch)
        d = self._tao_dot('DEMO-CNTT-III-2627', 'CDR_TH', 3, '2026-2027', '2027-01-16', '2027-01-17', 'Chuẩn đầu ra Công nghệ thông tin')
        ung = [s for s in k66 + k67 + k68 if s['ma_sv'] not in self.dat_th and rnd.random() < 0.8] + \
              [s for s in k69 if rnd.random() < 0.35]
        self.lich_cntt_iii = {s['ma_sv'] for s in ung}
        n = self._nhap(d, 'lich', self._luu_file(self.file_lich('Đợt III năm học 2026-2027', 'CNTT',
                                                                self._lich_rows(ung, '16/01/2027', ['C401', 'C402', 'C403', 'C404'])),
                                                 'da_nap_08_DS_thi_CDR_CNTT_Dot_III_2026-2027.xlsx'), 'DS_thi.xlsx')
        self.ok(f"{d['ma_dot']}: lịch thi {n} thí sinh (sắp thi)")

        # 6. CĐR NN đợt IV 2025-2026 (khóa 66–68)
        d = self._tao_dot('DEMO-CDRNN-IV-2526', 'CDR_NN', 4, '2025-2026', '2026-07-25', '2026-07-26', 'Chuẩn đầu ra Ngoại ngữ')
        ung = [s for s in k66 + k67 + k68 if s is not anh and rnd.random() < 0.75]
        if huy not in ung:
            ung.append(huy)
        rows_l = self._lich_rows(ung, '25/07/2026', ['C401', 'C402', 'C403'], ngay2='26/07/2026')
        self._nhap(d, 'lich', self._luu_file(self.file_lich('Đợt IV năm học 2025-2026', 'NN', rows_l, vd=True),
                                              'da_nap_09_DS_thi_CDR_NN_Dot_IV_2025-2026.xlsx'), 'DS_thi.xlsx')
        rows = []
        for s in ung:
            r = self._kq_nn(s, 78 if s is huy else None, vang=(s is not huy and rnd.random() < 0.06))
            rows.append(r)
            if r['tong'] >= 90:
                self.dat_nn.add(s['ma_sv'])
        n = self._nhap(d, 'diem', self._luu_file(self.file_kq('HỘI ĐỒNG KIỂM TRA CHUẨN ĐẦU RA NGOẠI NGỮ ĐỢT IV\nNĂM HỌC 2025-2026',
                                                              'KẾT QUẢ KIỂM TRA CHUẨN ĐẦU RA NGOẠI NGỮ ĐỢT IV NĂM HỌC 2025-2026', 'NN', rows),
                                                 'da_nap_10_KQ_CDR_NN_Dot_IV_2025-2026.xlsx'), 'KQ_NN.xlsx', 'cdr_nn')
        self._qd(d, '1603/QĐ-MĐC', '2026-08-08')
        self.ok(f"{d['ma_dot']}: lịch + {n} kết quả, QĐ công nhận")

        # 7. CĐR NN đợt I 2026-2027 – đã thi, CHƯA nhập kết quả (để nhập trực tiếp khi demo)
        d = self._tao_dot('DEMO-CDRNN-I-2627', 'CDR_NN', 1, '2026-2027', '2026-12-05', '2026-12-06', 'Chuẩn đầu ra Ngoại ngữ')
        ung = [s for s in k66 + k67 + k68 if s['ma_sv'] not in self.dat_nn and s is not anh and rnd.random() < 0.7]
        if huy not in ung:
            ung.insert(0, huy)
        self.lich_nn_i = {s['ma_sv'] for s in ung}
        rows_l = self._lich_rows(ung, '05/12/2026', ['C401', 'C402', 'C403'], ngay2='06/12/2026')
        n = self._nhap(d, 'lich', self._luu_file(self.file_lich('Đợt I năm học 2026-2027', 'NN', rows_l, vd=True),
                                                 'da_nap_11_DS_thi_CDR_NN_Dot_I_2026-2027.xlsx'), 'DS_thi.xlsx')
        rows = [self._kq_nn(s, 92 if s is huy else None, vang=(s is not huy and rnd.random() < 0.06)) for s in ung]
        self._luu_file(self.file_kq('HỘI ĐỒNG KIỂM TRA CHUẨN ĐẦU RA NGOẠI NGỮ ĐỢT I\nNĂM HỌC 2026-2027',
                                    'KẾT QUẢ KIỂM TRA CHUẨN ĐẦU RA NGOẠI NGỮ ĐỢT I NĂM HỌC 2026-2027', 'NN', rows),
                       '0_NHAP_TRUC_TIEP_KQ_CDR_NN_Dot_I_2026-2027.xlsx')
        self.ok(f"{d['ma_dot']}: lịch thi {n} thí sinh; kết quả để nhập khi demo (0_NHAP_TRUC_TIEP_...)")

        # 8. CĐR NN đợt II 2026-2027 – sắp thi
        d = self._tao_dot('DEMO-CDRNN-II-2627', 'CDR_NN', 2, '2026-2027', '2027-01-23', '2027-01-24', 'Chuẩn đầu ra Ngoại ngữ')
        ung = [s for s in k69 + k70 if rnd.random() < 0.35]
        n = self._nhap(d, 'lich', self._luu_file(self.file_lich('Đợt II năm học 2026-2027', 'NN',
                                                                self._lich_rows(ung, '23/01/2027', ['C401', 'C402'], ngay2='24/01/2027'), vd=True),
                                                 'da_nap_12_DS_thi_CDR_NN_Dot_II_2026-2027.xlsx'), 'DS_thi.xlsx')
        self.ok(f"{d['ma_dot']}: lịch thi {n} thí sinh (sắp thi)")
        self.luu_manifest()

    # ------------------------------------------------------------------ chứng chỉ
    def chung_chi(self):
        rnd = self.rnd
        sv = self.sv
        anh = sv['2391050001']
        chon = [anh] + [s for s in self.khoa_sv(2021) + self.khoa_sv(2022) + self.khoa_sv(2023)
                        if s['ma_sv'] not in self.dat_nn and s is not anh and s['ma_sv'] != '2391040012' and rnd.random() < 0.22]
        dm_cache = {}

        def danh_muc(khoa_so, loai):
            if (khoa_so, loai) not in dm_cache:
                ds = [x for x in self.get(CERT_SERVICE + 'danhmuc/', is_active='true', khoa=khoa_so) if x.get('loai') == loai]
                dm_cache[(khoa_so, loai)] = ds
            return dm_cache[(khoa_so, loai)]

        tao = 0
        for i, s in enumerate(chon):
            khoa_so = s['_nam'] - 1955
            ds = [x for x in danh_muc(khoa_so, 'NGOAI_NGU') if (x.get('bac') or 0) >= 3]
            uu = [x for x in ds if 'VSTEP' in x['ten_danh_muc'].upper()] or [x for x in ds if 'IELTS' in x['ten_danh_muc'].upper()] or ds
            if not uu:
                continue
            dm = uu[0] if s is anh else rnd.choice(uu[:4])
            ngay_cap = date(2026, rnd.randint(1, 11), rnd.randint(1, 28))
            if dm.get('cong_nhan_tu') and ngay_cap.isoformat() < dm['cong_nhan_tu']:
                ngay_cap = date.fromisoformat(dm['cong_nhan_tu']) + timedelta(days=30)
            so = f'DEMO-{"VS" if "VSTEP" in dm["ten_danh_muc"].upper() else "CC"}{2026}{i + 1:04d}'
            if self.get(CERT_SERVICE + 'chungchi/', sinh_vien_id=s['id']):
                continue
            cc = self.post(CERT_SERVICE + 'chungchi/', json_body={
                'sinh_vien_id': s['id'], 'danh_muc_id': dm['id'], 'so_chung_chi': so, 'ngay_cap': ngay_cap.isoformat(),
                'trang_thai': 'DAT', 'da_xet_duyet': True, 'hinh_thuc_xac_thuc': 'TRA_CUU',
                'ma_tra_cuu': 'Cổng tra cứu của đơn vị cấp', 'nguoi_xac_thuc': 'demo_canbo',
                'ngay_xac_thuc': datetime(2026, 12, 1, 9, 0).isoformat(),
                'ghi_chu_xac_minh': 'Đã công nhận theo danh sách được Hiệu trưởng duyệt (dữ liệu demo).'})
            self.ghi('chung_chi', cc.get('id'))
            self.dat_nn.add(s['ma_sv'])
            tao += 1
        self.luu_manifest()
        self.ok(f'{tao} chứng chỉ ngoại ngữ đã công nhận')

    # ------------------------------------------------------------------ lớp bồi dưỡng + đợt đăng ký TATC
    def lop_va_dang_ky(self):
        rnd = self.rnd
        lops = [('DEMO-NN01', 'Ôn thi CĐR Ngoại ngữ – Lớp 01', 'NN', '2027-01-04', '2027-03-06', 'Thứ 2, 5 · tiết 1-3 · C301', 'Nguyễn Thị Hằng', [(2, 1, 3), (5, 1, 3)], 'C301'),
                ('DEMO-NN02', 'Ôn thi CĐR Ngoại ngữ – Lớp 02', 'NN', '2027-01-05', '2027-03-07', '', 'Lê Vân Anh', [(3, 7, 9), (6, 7, 9)], 'C302'),
                ('DEMO-TH01', 'Ôn thi CĐR CNTT – Lớp 01', 'TH', '2027-01-04', '2027-02-26', '', 'Trần Minh Đức', [(4, 1, 3)], 'C401'),
                ('DEMO-TH02', 'Ôn thi CĐR CNTT – Lớp 02', 'TH', '2027-01-06', '2027-02-28', '', 'Phạm Quốc Bảo', [(7, 7, 9)], 'C402')]
        co = {l['ma_lop']: l for l in self.get(TRAINING_SERVICE + 'lop/')}
        ung = [s for s in self.khoa_sv(2022) + self.khoa_sv(NAM_CUOI) if s['ma_sv'] not in self.dat_nn]
        dk = 0
        for ma, ten, loai, bd, kt, _, gv, lich, phong in lops:
            if ma in co:                      # chạy lại: lớp đã có thì giữ nguyên
                self.ghi('lop', co[ma]['id'])
                continue
            lop = self.post(TRAINING_SERVICE + 'lop/', json_body={
                'ma_lop': ma, 'ten_lop': ten, 'loai': loai, 'bat_dau': bd, 'ket_thuc': kt, 'so_luong_toi_da': 40, 'trang_thai': 'OPEN'})
            self.ghi('lop', lop['id'])
            for thu, t1, t2 in lich:
                self.post(TRAINING_SERVICE + 'lich-hoc/', json_body={'lop': lop['id'], 'thu': thu, 'tiet_bat_dau': t1,
                                                                    'tiet_ket_thuc': t2, 'phong_hoc': phong, 'giang_vien': gv})
            for s in rnd.sample(ung, min(len(ung), rnd.randint(8, 16))):
                try:
                    self.post(TRAINING_SERVICE + 'dangky/', json_body={'sinh_vien_id': s['id'], 'lop': lop['id'],
                                                                       'trang_thai': rnd.choice(['PENDING', 'DA_DUYET', 'DA_DUYET'])})
                    dk += 1
                except Loi:
                    pass
        self.ok(f'{len(lops)} lớp bồi dưỡng, {dk} lượt đăng ký')

        # Đợt đăng ký nhóm học TATC (sinh viên tự chọn nhóm trên cổng sinh viên)
        k70 = [s for s in self.khoa_sv(2025)][:33]
        khai = self.sv['2591060021']
        if khai not in k70:
            k70[0] = khai
        ten_dot = 'Đăng ký nhóm học Tiếng Anh tăng cường – học kỳ 2 năm học 2026-2027'
        cu = [x for x in self.get(DANGKY + 'dot/') if x.get('name') == ten_dot]
        if cu:
            self.ghi('dot_dang_ky', cu[0]['id'])
            self.ok('Đợt đăng ký nhóm TATC đã có – giữ nguyên.')
            return
        wb = Workbook()
        ws = wb.active
        ws.append(['TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT'])
        ws.append(['THỜI KHÓA BIỂU – Ngày bắt đầu học kỳ: 18/01/2027'])
        ws.append(['Mã MH', 'Tên môn học', 'NH', 'Tổ TH', 'Số SV', 'Thứ', 'Tiết BĐ', 'Số tiết', 'Phòng', 'Thời gian học'])
        for g, (lich, phong) in enumerate((([2, 5], 'HNAB401'), ([3, 6], 'HNAB402'), ([4, 7], 'HNAB403')), 1):
            ws.append(['7010611', 'Tiếng Anh tăng cường 2', f'{g:02d}', None, 14, lich[0], 1 + 3 * (g - 1), 3, phong, '18/01/2027 - 25/04/2027'])
            ws.append([None, None, None, None, None, lich[1], 1 + 3 * (g - 1), 3, phong, '18/01/2027 - 25/04/2027'])
        tkb = self._luu_file(wb, 'da_nap_13_TKB_TATC.xlsx')
        now = datetime.now()
        c = self.post(DANGKY + 'dot/', data={'name': ten_dot, 'semester': 'Học kỳ 2', 'academic_year': '2026-2027',
                                             'start_at': (now - timedelta(days=1)).strftime('%Y-%m-%dT08:00'),
                                             'end_at': (now + timedelta(days=21)).strftime('%Y-%m-%dT17:00')},
                      files={'timetable_file': ('TKB_TATC.xlsx', tkb)})
        cid = c.get('id')
        self.ghi('dot_dang_ky', cid)
        self.luu_manifest()
        wb = Workbook()
        ws = wb.active
        ws.append(['Mẫu in: M9311.001'])
        ws.append(['Trường Đại Học Mỏ - Địa chất'])
        ws.append(['Danh sách sinh viên đăng ký học kỳ 2 - Năm học 2026-2027'])
        for g in range(3):
            ws.append([None, 'Môn học:', None, 'Tiếng Anh tăng cường 2 (7010611)'])
            ws.append([None, 'Nhóm:', None, f'{g + 1:02d}'])
            ws.append(['STT', 'Mã SV', None, 'Họ và tên SV', None, None, None, None, None, 'Ngày sinh', None, 'Phái', 'Mã lớp'])
            for i, s in enumerate(k70[g::3], 1):
                ws.append([i, s['ma_sv'], None, s['_ho'], None, None, None, s['_ten'], None,
                           date(2007, rnd.randint(1, 12), rnd.randint(1, 28)).strftime('%d/%m/%Y'), None,
                           s.get('gioi_tinh') or 'Nam', s.get('lop') or ''])
        r1 = self.post(DANGKY + f'dot/{cid}/import-sinh-vien/',
                       files={'file': ('DanhsachTATC.xlsx', self._luu_file(wb, 'da_nap_14_Danh_sach_dang_ky_TATC.xlsx'))})
        r2 = {'message': c.get('message', '')}
        self.post(DANGKY + f'dot/{cid}/mo-dong/', json_body={})
        self.ok(f"Đợt đăng ký nhóm TATC: {r1.get('message', '')} {r2.get('message', '')} Đã mở đăng ký.")

    # ------------------------------------------------------------------ đăng ký lớp bồi dưỡng CĐR
    def boi_duong_cdr(self):
        """Cấu hình ba loại lớp (CĐR Tin học, CĐR Ngoại ngữ, TATCPlus) theo 2 form của Trung tâm + tài khoản nhận học phí (giả)
        + đăng ký do cán bộ nhập hộ (không có số điện thoại). CĐR Tin học, hình thức trực tiếp đã đủ sĩ số tối thiểu -> trang
        tổng quan hiện cảnh báo. Sinh file sao kê mẫu tài khoản Trung tâm để demo đối soát học phí."""
        rnd = self.rnd
        bdu = DANGKY + 'bd/'
        self._req('PATCH', bdu + 'tai-khoan/', json={'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567891',
                                                       'ten_tai_khoan': 'TRUNG TAM NGOAI NGU - TIN HOC HUMG (DEMO)'})
        hd = ('(Dữ liệu demo) Quét mã QR trên trang này bằng app ngân hàng: số tiền và nội dung được điền sẵn đúng cú pháp. '
              'Có thể nộp trực tiếp tại Văn phòng Trung tâm.')
        zalo = cau_hoi_mau.mau('tatcplus')
        zalo[0].update(nhan='Tham gia nhóm Zalo lớp TATC năm 2027',
                       goi_y='(Dữ liệu demo) Link nhóm Zalo do Trung tâm thông báo cho đợt này.')
        cau_hinh = {
            'CDR_TH': {'hoc_phi': 868200, 'ten_mon': 'Bồi dưỡng và ôn luyện CĐR CNTT (CNTTplus01)',
                       'cau_hoi': cau_hoi_mau.mau('boi_duong')},
            'CDR_NN': {'hoc_phi': 1740200, 'ten_mon': 'Bồi dưỡng và ôn luyện CĐR Ngoại ngữ (cdrTA02)',
                       'cau_hoi': cau_hoi_mau.mau('boi_duong')},
            'TATCPLUS': {'hoc_phi': 1635300, 'ten_mon': 'Tiếng Anh tăng cường TATCPlus', 'si_so_toi_thieu': 15,
                         'cac_dot_bao_luu': 'Đợt 3 năm 2026 (Tháng 9, 10 năm 2026)\nĐợt 4 năm 2026 (Tháng 10, 11 năm 2026)',
                         'cau_hoi': zalo}}
        for loai, them_ch in cau_hinh.items():
            self._req('PATCH', bdu + f'cau-hinh/{loai}/', json=dict({
                'mo_dang_ky': '1', 'si_so_toi_thieu': 20, 'si_so_toi_da': 40, 'cho_truc_tiep': '1', 'cho_truc_tuyen': '1',
                'huong_dan_nop_tien': hd}, **them_ch))
        nhan_vat = {nv['ma_sv'] for nv in NHAN_VAT}
        chua_th = [s for s in self.khoa_sv(NAM_CUOI) + self.khoa_sv(2024) if s['ma_sv'] not in self.dat_th
                   and s['ma_sv'] not in nhan_vat]
        chua_nn = [s for s in self.khoa_sv(NAM_CUOI) + self.khoa_sv(2024) if s['ma_sv'] not in self.dat_nn
                   and s['ma_sv'] not in nhan_vat]
        rnd.shuffle(chua_th)
        rnd.shuffle(chua_nn)
        tao = {'CDR_TH': [], 'CDR_NN': [], 'TATCPLUS': []}

        def them(loai, s, hinh_thuc, ghi_chu='', bao_luu_tu='', tra_loi=None):
            khoa = s.get('khoa_hoc') or (f"K{s['_nam'] - 1955}" if s.get('_nam') else '')
            try:
                d = self.post(bdu + 'dang-ky/them/', json_body={
                    'loai': loai, 'ma_sv': s['ma_sv'], 'ho_ten': s['ho_ten'], 'lop': s.get('lop') or '',
                    'khoa': khoa, 'hinh_thuc': hinh_thuc, 'ghi_chu': ghi_chu, 'bao_luu_tu': bao_luu_tu,
                    'tra_loi': tra_loi or {}})
            except Loi:
                return None
            self.ghi('dang_ky_bd', d['id'])
            tao[loai].append(d['id'])
            return d['id']

        them('CDR_TH', self.sv['2694010007'], 'OFFLINE')     # Trang: vừa đăng ký, chưa đối soát (demo Cổng sinh viên)
        for s in chua_th[:21]:
            them('CDR_TH', s, 'OFFLINE')
        for s in chua_th[21:26]:
            them('CDR_TH', s, 'ONLINE', 'Học buổi tối')
        for s in chua_nn[:6]:
            them('CDR_NN', s, rnd.choice(['OFFLINE', 'OFFLINE', 'ONLINE']))
        th = tao['CDR_TH'][1:]                                # bỏ Trang
        self.post(bdu + 'dang-ky/trang-thai/', json_body={'ids': th[:16] + th[21:24], 'trang_thai': 'DA_DOI_SOAT'})
        self.post(bdu + 'dang-ky/trang-thai/', json_body={'ids': th[14:16], 'trang_thai': 'BAO_LUU'})
        self.post(bdu + 'dang-ky/trang-thai/', json_body={'ids': th[20:21], 'trang_thai': 'HUY',
                                                          'ly_do': 'Sinh viên đăng ký thi lại, không học lớp bồi dưỡng'})
        self.post(bdu + 'dang-ky/trang-thai/', json_body={'ids': tao['CDR_NN'][:2], 'trang_thai': 'DA_DOI_SOAT'})
        # TATCPlus: sinh viên khóa mới chưa đủ điều kiện học tiếng Anh chính khóa; 1 bạn bảo lưu từ đợt trước (không nộp tiền)
        k_moi = [s for s in self.khoa_sv(2026) + self.khoa_sv(2025) if s['ma_sv'] not in self.dat_nn
                 and s['ma_sv'] not in nhan_vat]
        rnd.shuffle(k_moi)
        tatc = []
        for i, s in enumerate(k_moi[:7]):
            if them('TATCPLUS', s, 'OFFLINE' if i % 3 else 'ONLINE',
                    bao_luu_tu='Đợt 3 năm 2026 (Tháng 9, 10 năm 2026)' if i == 6 else '',
                    tra_loi={'q1': 'Chưa tham gia' if i in (2, 5) else 'Đã tham gia'}):
                tatc.append(s)
        self.luu_manifest()
        self.sao_ke_hoc_phi(chua_th, chua_nn, tatc)
        self.ok(f"CĐR Tin học: {len(tao['CDR_TH'])} đăng ký – trực tiếp đủ sĩ số mở lớp (cảnh báo trên trang tổng quan); "
                f"CĐR Ngoại ngữ: {len(tao['CDR_NN'])} đăng ký; TATCPlus: {len(tao['TATCPLUS'])} đăng ký (1 bảo lưu). "
                "Sinh viên 2694010007 (Trang) có đăng ký CĐR Tin học chờ nộp học phí (có mã QR).")

    def sao_ke_hoc_phi(self, chua_th, chua_nn, tatc):
        """File 2_SAO_KE_HOC_PHI_DEMO.xlsx: sao kê tài khoản Trung tâm, nội dung theo cú pháp 2 form (không ghi số điện thoại).
        Kết quả khi tải lên: 5 khớp, 1 chuyển thiếu, 1 đã nộp trước đó, các dòng thu khác (HSK, ƯDCNTT…) không khớp."""
        import unicodedata

        def bo_dau(t):
            t = unicodedata.normalize('NFD', t.replace('Đ', 'D').replace('đ', 'd'))
            return ''.join(c for c in t if unicodedata.category(c) != 'Mn')
        th, nn = chua_th, chua_nn       # thứ tự như lúc tạo: th[0..15] đã đối soát, th[16..19] chờ nộp; nn[2..5] chờ nộp
        dong = []
        if len(tatc) >= 3:
            a, b, c = tatc[:3]
            dong += [(1635300, f"{a['ma_sv']} {bo_dau(a['ho_ten']).replace(' ', '')} TATCPlus K{a.get('_nam', 2026) - 1955}"),
                     (1635300, f"MBVCB.12345678.{b['ma_sv']} {bo_dau(b['ho_ten']).upper()} TATCPLUS.CT tu 0123456789"),
                     (1000000, f"{c['ma_sv']} {bo_dau(c['ho_ten']).replace(' ', '')} TATCPlus")]       # chuyển thiếu
        if len(nn) > 3:
            dong += [(1740200, f"{nn[2]['ma_sv']}.{bo_dau(nn[2]['ho_ten'])}.cdrTA02"),
                     (1740200, f"{nn[3]['ma_sv']} {bo_dau(nn[3]['ho_ten']).upper()} CDRTA02")]
        if len(th) > 17:
            dong += [(868200, f"{th[16]['ma_sv']}.{bo_dau(th[16]['ho_ten'])}.CNTTplus01"),
                     (868200, f"{th[0]['ma_sv']}.{bo_dau(th[0]['ho_ten'])}.CNTTplus01"),             # đã đối soát trước đó
                     (500000, f"NOP LE PHI THI UDCNTT CB {th[17]['ma_sv']} {bo_dau(th[17]['ho_ten']).upper()}")]
        dong += [(1200000, 'LE PHI THI HSK3 THANG 1 2027 NGUYEN VAN B'), (2500000, 'HOC PHI LOP TIENG TRUNG HSK K15'),
                 (350000, 'PHI CAP LAI CHUNG CHI TIN HOC')]
        self.rnd.shuffle(dong)
        wb = Workbook()
        ws = wb.active
        ws.title = 'SaoKe'
        ws.append(['SAO KÊ TÀI KHOẢN (DỮ LIỆU DEMO)'])
        ws.append(['Tài khoản: 1234567891 – TRUNG TAM NGOAI NGU - TIN HOC HUMG (DEMO)'])
        ws.append([])
        ws.append(['STT', 'Ngày giao dịch', 'Số tham chiếu', 'Ghi nợ', 'Ghi có', 'Mô tả'])
        for i, (tien, nd) in enumerate(dong, 1):
            ws.append([i, f'{3 + i % 6:02d}/01/2027', _so_tham_chieu(), None, tien, nd])
        for c, w in zip('ABCDEF', (6, 16, 18, 10, 12, 70)):
            ws.column_dimensions[c].width = w
        self._luu_file(wb, '2_SAO_KE_HOC_PHI_DEMO.xlsx')

    # ------------------------------------------------------------------ thông báo, cảnh báo, hỗ trợ, tư vấn
    def thong_bao(self):
        rnd = self.rnd
        tb = [('Lịch kiểm tra chuẩn đầu ra CNTT đợt III năm học 2026-2027',
               'Trung tâm thông báo lịch kiểm tra chuẩn đầu ra CNTT đợt III năm học 2026-2027 ngày 16–17/01/2027 tại phòng máy nhà C. '
               'Sinh viên xem phòng thi, ca thi tại mục Lịch thi trên trang cá nhân.'),
              ('Kết quả kiểm tra chuẩn đầu ra Ngoại ngữ đợt IV năm học 2025-2026',
               'Kết quả đã được Hội đồng công nhận theo Quyết định số 1603/QĐ-MĐC ngày 08/08/2026. Sinh viên xem kết quả tại trang cá nhân.'),
              ('Mở đăng ký nhóm học Tiếng Anh tăng cường học kỳ 2',
               'Sinh viên có tên trong danh sách học Tiếng Anh tăng cường đăng nhập Cổng sinh viên, mục Đăng ký lớp, chọn nhóm học trước hạn đóng đăng ký.'),
              ('Hướng dẫn nộp chứng chỉ quy đổi chuẩn đầu ra',
               'Sinh viên nộp đơn đề nghị công nhận và bản gốc chứng chỉ tại Trung tâm. Chứng chỉ được ghi nhận trên phần mềm sau khi có danh sách được Hiệu trưởng duyệt.')]
        for t, nd in tb:
            x = self.post(NOTIFICATION_SERVICE + 'thongbao/', json_body={'tieu_de': t, 'noi_dung': nd, 'loai': 'ACADEMIC'})
            self.ghi('thong_bao', x.get('id'))
        huy = self.sv['2391040012']
        k68_chua = [s for s in self.khoa_sv(NAM_CUOI) if s['ma_sv'] not in self.dat_nn or s['ma_sv'] not in self.dat_th]
        nhan = [huy] + [s for s in k68_chua if s is not huy][:24]
        for s in nhan:
            thieu = [t for t, ok in (('Ngoại ngữ', s['ma_sv'] in self.dat_nn), ('Tin học', s['ma_sv'] in self.dat_th)) if not ok]
            x = self.post(NOTIFICATION_SERVICE + 'canhbao/', json_body={
                'sinh_vien_id': s['id'], 'ma_sv': s['ma_sv'], 'ho_ten': s.get('ho_ten', ''), 'email': f"{s['ma_sv']}@student.humg.edu.vn",
                'tieu_de': 'Nhắc hoàn thành chuẩn đầu ra trước khi xét giao đồ án / khóa luận',
                'noi_dung': f"Em chưa hoàn thành chuẩn đầu ra {', '.join(thieu)}. Em đăng ký kiểm tra đợt gần nhất hoặc nộp chứng chỉ quy đổi tại Trung tâm.",
                'ly_do': 'Chưa đạt: ' + ', '.join(thieu), 'muc_do': 'HIGH' if len(thieu) == 2 else 'MEDIUM',
                'gui_email': False, 'da_gui': True, 'dot_gui': 'Nhắc khóa 68 – tháng 12/2026', 'nguoi_gui': 'demo_canbo', 'tu_dong': False})
            self.ghi('canh_bao', x.get('id'))
        yc = [(huy, 'DIEM_THI', 'Hỏi lịch trả kết quả CĐR Ngoại ngữ đợt I', 'Em đã thi ngày 05/12/2026, khi nào có kết quả ạ?',
               'Kết quả dự kiến công bố trong tháng 12/2026, em theo dõi trang cá nhân nhé.'),
              (self.sv['2391050001'], 'CHUNG_CHI', 'Nộp chứng chỉ VSTEP bậc 3', 'Em muốn hỏi thủ tục nộp chứng chỉ VSTEP để xét chuẩn đầu ra.',
               'Em nộp đơn và bản gốc tại Trung tâm, phòng 103 nhà C. Chứng chỉ của em đã được công nhận.'),
              (rnd.choice(self.khoa_sv(2022)), 'LICH_THI', 'Xin đổi ca thi CĐR CNTT', 'Em trùng lịch học, xin đổi sang ca chiều được không ạ?', None),
              (rnd.choice(self.khoa_sv(2025)), 'LOP_BOI_DUONG', 'Hỏi về nhóm học Tiếng Anh tăng cường', 'Em chưa thấy tên trong danh sách nhóm học.', None)]
        for s, loai, td, nd, tl in yc:
            x = self.post(NOTIFICATION_SERVICE + 'yeucau/', json_body={'sinh_vien_id': s['id'], 'ma_sv': s['ma_sv'], 'ho_ten': s.get('ho_ten', ''),
                                                                      'email': f"{s['ma_sv']}@student.humg.edu.vn", 'loai': loai, 'tieu_de': td, 'noi_dung': nd})
            self.ghi('yeu_cau', x.get('id'))
            if tl:
                self.post(NOTIFICATION_SERVICE + f"yeucau/{x['id']}/phan-hoi/", data={'noi_dung': tl, 'nguoi_gui': 'demo_canbo'})
        tv = [(huy, 'Em nên đăng ký lớp ôn CĐR Ngoại ngữ tháng 01/2027 và theo dõi kết quả đợt I.', 'demo_cvht', 'teacher'),
              (self.sv['2391050001'], 'Em đã đạt đủ chuẩn đầu ra, đủ điều kiện xét giao khóa luận.', 'demo_cvht', 'teacher')]
        for s in [x for x in self.khoa_sv(NAM_CUOI) if x['ma_sv'] not in self.dat_nn][:4]:
            tv.append((s, 'Trung tâm đã nhắc qua email; em cần đăng ký kiểm tra Ngoại ngữ đợt gần nhất.', 'demo_canbo', 'staff'))
        for s, nd, ng, vt in tv:
            self.post(STUDENT_SERVICE + 'ghi-chu-tu-van/', json_body={'sinh_vien': s['id'], 'noi_dung': nd, 'nguoi_tao': ng, 'vai_tro': vt,
                                                                      'sinh_vien_xem_duoc': True})
        self.luu_manifest()
        self.ok(f'{len(tb)} thông báo, {len(nhan)} cảnh báo, {len(yc)} yêu cầu hỗ trợ, {len(tv)} ý kiến tư vấn')

    # ------------------------------------------------------------------ đợt xét
    def dot_xet(self):
        """CĐR Ngoại ngữ và CĐR Tin học xét riêng -> mỗi mốc lập HAI danh sách (một chuẩn / danh sách)."""
        # lập và chốt bằng tài khoản demo_canbo -> lịch sử ghi đúng người lập, người chốt
        h = {'Authorization': f"Bearer {_mint_user_token(User.objects.get(username='demo_canbo')).access_token}"}
        co = {d['ten']: d for d in self.get(STUDENT_SERVICE + 'cdr/dot-xet/')}
        TEN = {'NN': 'CĐR Ngoại ngữ', 'TH': 'CĐR Tin học'}
        for mon in ('NN', 'TH'):
            ten = f'{TEN[mon]} – rà soát xét giao đồ án / khóa luận, khóa 68'
            d = co.get(ten) or self._req('POST', STUDENT_SERVICE + 'cdr/dot-xet/', headers=h, json={
                'ten': ten, 'mon': mon, 'loai_moc': 'DA_KL', 'ngay_xet': '2027-01-15', 'khoa_hoc': 'K68',
                'can_cu': 'Kế hoạch đào tạo năm học 2026-2027'})
            self.ghi('dot_xet', d.get('id'))
        self.ok('Đợt rà soát khóa 68, xét ngày 15/01/2027: 2 danh sách (CĐR Ngoại ngữ, CĐR Tin học) đang rà soát, chưa chốt')
        # Danh sách đã chốt gửi Phòng Đào tạo: đã chốt thì không xoá được (giữ lịch sử) -> lần nạp sau dùng lại
        chot = []
        for mon in ('NN', 'TH'):
            ten = f'{TEN[mon]} – danh sách xét công nhận tốt nghiệp khóa 67, tháng 12/2026'
            d = co.get(ten)
            if not d:
                d = self._req('POST', STUDENT_SERVICE + 'cdr/dot-xet/', headers=h, json={
                    'ten': ten, 'mon': mon, 'loai_moc': 'TOT_NGHIEP', 'ngay_xet': '2026-12-10', 'khoa_hoc': 'K67',
                    'can_cu': 'Kế hoạch xét công nhận tốt nghiệp tháng 12/2026'})
                d = self._req('POST', STUDENT_SERVICE + f"cdr/dot-xet/{d['id']}/chot/", headers=h, json={})
            chot.append(d.get('id'))
            self.ok(f"Đã chốt gửi Phòng ĐT – {TEN[mon]} khóa 67: {d.get('so_dat')}/{d.get('so_sv')} sinh viên đạt")
        self.mf['dot_xet_da_chot'] = chot
        self.luu_manifest()

    # ------------------------------------------------------------------ CMS
    def _anh(self, ten):
        p = DEMO_DIR / 'anh' / ten
        x = self.post(CMS_SERVICE + 'anh-tai-len/', files={'upload': (ten, p.read_bytes(), 'image/jpeg')})
        self.ghi('anh', x.get('id'))
        return x.get('url')

    def cms(self):
        dms = {d.get('slug'): d for d in self.get(CMS_SERVICE + 'danhmuc/')}
        tin = dms.get('tin-tuc') or next(iter(dms.values()), None)
        if not tin:
            tin = self.post(CMS_SERVICE + 'danhmuc/', json_body={'name': 'Tin tức', 'slug': 'tin-tuc', 'is_active': True,
                                                                 'show_on_navbar': True, 'show_on_homepage': True})
            self.ghi('danh_muc_cms', tin['id'])
        bai = [('tin-ket-qua-cntt.jpg', 'Công bố kết quả kiểm tra chuẩn đầu ra CNTT đợt II năm học 2026-2027',
                'Hội đồng đã công nhận kết quả kiểm tra chuẩn đầu ra CNTT đợt II năm học 2026-2027. Sinh viên xem điểm trắc nghiệm, thực hành tại trang cá nhân.', True),
               ('tin-lich-thi.jpg', 'Lịch kiểm tra chuẩn đầu ra Ngoại ngữ đợt II năm học 2026-2027',
                'Kỳ kiểm tra diễn ra ngày 23–24/01/2027. Thí sinh mang thẻ sinh viên và căn cước, có mặt trước giờ thi 30 phút.', True),
               ('tin-tatc.jpg', 'Mở đăng ký nhóm học Tiếng Anh tăng cường học kỳ 2',
                'Sinh viên chọn nhóm học trên Cổng sinh viên. Mỗi nhóm tối đa 14 sinh viên, học tại nhà A.', False),
               ('tin-chung-chi.jpg', 'Hướng dẫn công nhận chứng chỉ quy đổi chuẩn đầu ra',
                'Sinh viên nộp đơn và bản gốc chứng chỉ tại Trung tâm. Danh sách được trình Hiệu trưởng duyệt trước khi ghi nhận trên phần mềm.', False),
               ('tin-thong-ke.jpg', 'Tổng kết công tác chuẩn đầu ra tin học, ngoại ngữ năm 2026',
                'Năm 2026 Trung tâm tổ chức nhiều đợt kiểm tra chuẩn đầu ra và lớp bồi dưỡng, hỗ trợ sinh viên hoàn thành chuẩn đúng tiến độ.', False)]
        for i, (anh, td, tom, nb) in enumerate(bai):
            p = DEMO_DIR / 'anh' / anh
            x = self.post(CMS_SERVICE + 'baiviet/', data={
                'tieu_de': td, 'summary': tom, 'noi_dung': f'<p>{tom}</p><p>Mọi thắc mắc xin liên hệ Trung tâm Ngoại ngữ - Tin học HUMG.</p>',
                'category_id': tin['id'], 'is_published': 'true', 'noi_bat': 'true' if nb else 'false',
                'ngay_dang': (datetime(2026, 12, 15, 8, 0) - timedelta(days=4 * i)).isoformat(), 'ten_nguoi_dang': 'Trung tâm NN-TH'},
                files={'anh_bia': (anh, p.read_bytes(), 'image/jpeg')})
            self.ghi('bai_viet', x.get('id'))
        sl = [('banner-chuan-dau-ra.jpg', 'Theo dõi chuẩn đầu ra', 'CHUẨN ĐẦU RA TIN HỌC, NGOẠI NGỮ',
               'Xem tình trạng đạt chuẩn, kết quả thi và chứng chỉ của bạn ở một nơi', 'Ngoại ngữ, Tin học, Chứng chỉ', 'Trang cá nhân', '/dashboard/'),
              ('banner-lich-thi.jpg', 'Lịch kiểm tra tháng 01/2027', 'LỊCH KIỂM TRA CHUẨN ĐẦU RA',
               'CĐR CNTT 16–17/01 · CĐR Ngoại ngữ 23–24/01/2027', 'CNTT, Ngoại ngữ', 'Xem lịch thi', '/lich-thi/'),
              ('banner-tieng-anh.jpg', 'Tiếng Anh tăng cường', 'ĐĂNG KÝ NHÓM HỌC TIẾNG ANH TĂNG CƯỜNG',
               'Học kỳ 2 năm học 2026-2027 – chọn nhóm học trên Cổng sinh viên', 'Học kỳ 2, 3 nhóm', 'Đăng ký ngay', '/dang-ky-lop-tdnn/')]
        for i, (anh, dong_tren, td, dd, nhan, nut, link) in enumerate(sl, 1):
            x = self.post(CMS_SERVICE + 'slider/', json_body={
                'tieu_de': td, 'hinh_anh': self._anh(anh), 'dong_tren': dong_tren, 'dong_duoi': dd, 'mo_ta': '', 'nhan': nhan,
                'nut_chinh': nut, 'duong_dan': link, 'nut_phu': 'Liên hệ Trung tâm', 'duong_dan_phu': '/lien-he/',
                'hien_chu': True, 'thu_tu': i, 'is_active': True})
            self.ghi('slider', x.get('id'))
        vb = [('Quy định chuẩn trình độ ngoại ngữ và công nghệ thông tin', 'QUY_CHE', '1164/QĐ-MĐC', '2021-12-02',
               'Quy định chuẩn trình độ ngoại ngữ và công nghệ thông tin đối với sinh viên Trường Đại học Mỏ - Địa chất. '
               '(Dữ liệu demo: chưa đính kèm bản gốc.)'),
              ('Mẫu đơn đề nghị công nhận chứng chỉ quy đổi chuẩn đầu ra', 'BIEU_MAU', '', None,
               'Sinh viên điền đơn, nộp kèm bản gốc chứng chỉ tại Trung tâm. (Dữ liệu demo: chưa đính kèm mẫu đơn.)'),
              ('Hướng dẫn đăng ký kiểm tra chuẩn đầu ra tin học, ngoại ngữ', 'HUONG_DAN', '', None,
               'Lịch đăng ký, lệ phí và các bước đăng ký kiểm tra chuẩn đầu ra. (Dữ liệu demo.)')]
        for i, (td, loai, so, ngay, nd) in enumerate(vb, 1):
            x = self.post(CMS_SERVICE + 'van-ban/', json_body={'tieu_de': td, 'loai': loai, 'so_hieu': so, 'ngay_ban_hanh': ngay,
                                                              'noi_dung': nd, 'thu_tu': i, 'is_active': True,
                                                              'ten_nguoi_dang': 'Trung tâm NN-TH'})
            self.ghi('van_ban', x.get('id'))
        self.luu_manifest()
        self.ok(f'{len(bai)} tin tức có ảnh bìa, {len(sl)} ảnh trang chủ, {len(vb)} văn bản')

    # ------------------------------------------------------------------ tài khoản
    def tai_khoan(self):
        khoa_cntt = self.khoa.get('105', {})
        ds = [('demo_quantri', 'admin', 'Quản trị hệ thống', {}, 'Vũ Đức', 'Long'),
              ('demo_canbo', 'staff', 'Cán bộ Trung tâm', {}, 'Nguyễn Thu', 'Hà'),
              ('demo_phongdt', 'phong_dt', 'Phòng Đào tạo', {}, 'Trần Văn', 'Bình'),
              ('demo_ctsv', 'ctsv', 'Phòng CTCT-SV', {}, 'Lê Thị', 'Mai'),
              ('demo_khoa', 'khoa', f"Cán bộ {khoa_cntt.get('ten_khoa', 'khoa CNTT')}",
               {'khoa_id': khoa_cntt.get('id'), 'ten_khoa': khoa_cntt.get('ten_khoa', '')}, 'Phạm Minh', 'Tuấn'),
              ('demo_cvht', 'teacher', 'Cố vấn học tập lớp DCCNTT68A', {'lop_phu_trach': 'DCCNTT68A'}, 'Đỗ Thanh', 'Hương')]
        for nv in NHAN_VAT:
            s = self.sv[nv['ma_sv']]
            ds.append((nv['ma_sv'], 'student', f"Sinh viên {nv['ho']} {nv['ten']}", {'ma_sv': nv['ma_sv']}, nv['ho'], nv['ten']))
        self.tk_list = []
        for username, role, mo_ta, extra, ho, ten in ds:
            u, _ = User.objects.get_or_create(username=username)
            u.last_name, u.first_name = ho, ten          # như form Người dùng & vai trò: last_name = Họ và đệm, first_name = Tên
            u.is_staff = u.is_superuser = role == 'admin'
            u.email = f'{username}@student.humg.edu.vn' if role == 'student' else f'{username}@demo.humg.edu.vn'
            u.is_active = True
            u.set_password(PASSWORD)
            u.save()
            p, _ = UserProfile.objects.get_or_create(user=u)
            p.role = role
            if hasattr(p, 'phai_doi_mat_khau'):
                p.phai_doi_mat_khau = False
            for k, v in extra.items():
                setattr(p, k, v)
            p.save()
            self.ghi('tai_khoan', username)
            self.tk_list.append((username, mo_ta))
        self.luu_manifest()
        self.ok(f'{len(ds)} tài khoản demo')

    # ------------------------------------------------------------------ đăng ký kiểm tra CĐR (thay form MS Forms)
    def ngay_nghi_de_xuat(self):
        """V16–V18: hai ngày nghỉ (Tết Dương lịch, Tết Nguyên đán – ngày dự kiến của bản demo) rơi vào lịch nhóm TATC;
        ba đề xuất bảo lưu trong đợt TATC: một chờ duyệt, một đã duyệt, một bị từ chối. Sinh viên Khải (tài khoản demo)
        để trống để tự gửi đề xuất khi demo. Danh mục khóa học, học kỳ: chỉ thêm mục còn thiếu, không xoá khi --xoa."""
        rnd = random.Random(2028)
        co = {(h['name'], h['start_date'], h['end_date']): h['id'] for h in self.get(DANGKY + 'ngay-nghi/').get('items', [])}
        n_nghi = 0
        for ten, tu, den, gc in (('Tết Dương lịch', '2027-01-01', '2027-01-01', '(Dữ liệu demo)'),
                                 ('Tết Nguyên đán (demo)', '2027-02-01', '2027-02-14',
                                  '(Dữ liệu demo) Ngày dự kiến – thay bằng thông báo chính thức của Nhà trường.')):
            if (ten, tu, den) in co:
                continue
            h = self.post(DANGKY + 'ngay-nghi/', json_body={'name': ten, 'start_date': tu, 'end_date': den, 'note': gc,
                                                            'nguoi_tao': 'demo_canbo'})
            self.ghi('ngay_nghi', h['id'])
            n_nghi += 1
        self.luu_manifest()
        ok = [f'{n_nghi} ngày nghỉ mới']
        did = (self.mf.get('dot_dang_ky') or [None])[-1]
        if did:
            d = self.get(DANGKY + f'dot/{did}/')
            if not d.get('stats', {}).get('pending_requests') and not d.get('stats', {}).get('deferred_total'):
                ds = [x for x in d.get('students', []) if x['student_code'] != '2591060021' and x.get('group_id')]
                chon = rnd.sample(ds, min(3, len(ds)))
                ly_do = ['Đi thực tập ngoài tỉnh đến hết tháng 3/2027, xin học đợt sau.',
                         'Trùng lịch học phần chuyên ngành, xin bảo lưu sang đợt sau.',
                         'Lịch làm thêm buổi sáng thay đổi, xin học đợt sau.']
                rids = []
                for st, ld in zip(chon, ly_do):
                    self.post(DANGKY + f"sv/{st['student_code']}/dot/{did}/de-xuat/", json_body={'kind': 'DEFER', 'reason': ld})
                for r in self.get(DANGKY + f'dot/{did}/de-xuat/', status='PENDING').get('items', []):
                    rids.append(r['id'])
                if len(rids) >= 3:
                    self.post(DANGKY + f'dot/{did}/de-xuat/{rids[0]}/', json_body={
                        'action': 'approve', 'decision_note': 'Đồng ý bảo lưu, đăng ký lại ở đợt sau.', 'nguoi_duyet': 'demo_canbo'})
                    self.post(DANGKY + f'dot/{did}/de-xuat/{rids[1]}/', json_body={
                        'action': 'reject', 'decision_note': 'Lịch học phần đã được Phòng Đào tạo điều chỉnh, không trùng nữa.',
                        'nguoi_duyet': 'demo_canbo'})
                ok.append(f'{len(rids)} đề xuất bảo lưu trong đợt TATC (1 duyệt, 1 từ chối, 1 chờ duyệt)')
        # Danh mục khóa học (K = năm nhập học - 1955) và học kỳ: thêm nếu còn thiếu (đây là danh mục thật, không xoá).
        kh = {k['nam_nhap_hoc'] for k in self.get(STUDENT_SERVICE + 'khoa-hoc/')}
        them_kh = 0
        for nam in range(2017, 2027):
            if nam not in kh:
                self.post(STUDENT_SERVICE + 'khoa-hoc/', json_body={'ma': f'K{nam - 1955}', 'nam_nhap_hoc': nam,
                                                                    'nam_tot_nghiep_du_kien': nam + 4, 'is_active': nam >= 2020})
                them_kh += 1
        hk = {(h['nam_hoc'], h['loai']) for h in self.get(STUDENT_SERVICE + 'hoc-ky/')}
        them_hk = 0
        for nh in ('2025-2026', '2026-2027'):
            for loai in ('HK1', 'HK2', 'HE'):
                if (nh, loai) not in hk:
                    self.post(STUDENT_SERVICE + 'hoc-ky/', json_body={'nam_hoc': nh, 'loai': loai})
                    them_hk += 1
        ok.append(f'danh mục: thêm {them_kh} khóa, {them_hk} học kỳ')
        self.ok(' · '.join(ok))

    def dang_ky_thi(self):
        """Giống form "Đăng ký kiểm tra CĐR ngoại ngữ, CNTT" Trung tâm đang dùng: mỗi môn một đợt, thi đủ 250.000 đồng
        (MS01 ngoại ngữ, MS02 CNTT), bảo lưu một phần 150.000 đồng (MS03, MS04), vào tài khoản Nhà trường, hạn 17h00,
        nội dung "MSSV.Hoten.SĐT.MS0x". Đăng ký mẫu do cán bộ nhập hộ (không có số điện thoại), vài đăng ký bảo lưu. Một
        sinh viên khóa 67 có tài khoản để tự đăng ký khi demo; file sao kê mẫu có giao dịch quét QR, chuyển tay theo cú
        pháp form, kiểu cũ có mã DT. Dùng chuỗi ngẫu nhiên riêng nên không đổi số liệu các bước trước."""
        rnd = random.Random(2027)
        dkt = EXAM_SERVICE + 'dangkythi/'
        tk = self.get(dkt + 'tai-khoan/')
        if not tk.get('du'):
            self._req('PATCH', dkt + 'tai-khoan/', json={
                'ngan_hang_bin': '970418', 'so_tai_khoan': '1234567890',
                'ten_tai_khoan': 'TRUONG DAI HOC MO - DIA CHAT (DEMO)'})
            self.mf['tai_khoan_le_phi_demo'] = True
        hd = ('(Dữ liệu demo) Sinh viên làm đủ 2 bước trước hạn mới có tên trong danh sách kiểm tra: (1) đăng ký trên '
              'Cổng sinh viên; (2) quét mã QR để chuyển khoản lệ phí – mã QR đã điền sẵn tài khoản Nhà trường, số tiền và '
              'nội dung, không sửa nội dung. Chuyển khoản thủ công thì ghi đúng cú pháp MSSV.Hoten.SĐT.MS0x. Sinh viên '
              'đã đạt một phần ở đợt trước (trong 24 tháng) chọn "Bảo lưu một phần" khi đăng ký. Lịch kiểm tra công bố trên Cổng sinh viên, fanpage và website Trung tâm sau khi '
              'hết hạn đăng ký.')
        han = '2027-02-26T17:00'
        dot_th = self._tao_dot('DEMO-CNTT-IV-2627', 'CDR_TH', 4, '2026-2027', '2027-03-13', '2027-03-14',
                               'Chuẩn đầu ra Công nghệ thông tin')
        dot_nn = self._tao_dot('DEMO-CDRNN-III-2627', 'CDR_NN', 3, '2026-2027', '2027-03-20', '2027-03-21',
                               'Chuẩn đầu ra Ngoại ngữ')
        cac_dot_bl = '\n'.join(('Đợt I năm học 2025-2026', 'Đợt II+III năm học 2025-2026',
                                 'Đợt IV, V, VI, VII năm học 2025-2026', 'Đợt I năm học 2026-2027',
                                 'Đợt II năm học 2026-2027'))                 # như Câu 5 của form
        # Câu hỏi riêng của đợt theo form cũ: "xin hoãn / vắng thi đợt trước" (tên đợt trước đổi theo từng đợt)
        # Điểm tối thiểu của phần bảo lưu: đợt CNTT đặt 20/20 (dữ liệu demo, Trung tâm quyết định); đợt NN để trống ->
        # danh sách chỉ hiện điểm để cán bộ xem
        for d, truoc, ng in ((dot_th, 'Đợt III năm học 2026-2027', ('20', '20')), (dot_nn, 'Đợt II năm học 2026-2027', ('', ''))):
            self._req('PATCH', dkt + f"dot/{d['id']}/cau-hinh/", json={
                'mo_dang_ky': '1', 'han_dang_ky': han, 'le_phi': '250000', 'le_phi_bao_luu': '150000',
                'cac_dot_bao_luu': cac_dot_bl, 'huong_dan_nop_tien': hd,
                'cau_hoi': cau_hoi_mau.mau('thi_cdr', truoc), 'nguong_bao_luu_1': ng[0], 'nguong_bao_luu_2': ng[1]})
        # Form đăng ký chứng nhận: cách nhận (câu "người nhận hộ" chỉ hiện khi nhờ nhận hộ)
        self._req('PATCH', CERT_SERVICE + 'chungnhan/cau-hinh/', json={'cau_hoi': cau_hoi_mau.mau('chung_nhan')})

        nhan_vat = {nv['ma_sv'] for nv in NHAN_VAT}
        lich_th, lich_nn = getattr(self, 'lich_cntt_iii', set()), getattr(self, 'lich_nn_i', set())
        cu = sorted([s for nam in (2021, 2022, 2023) for s in self.khoa_sv(nam)], key=lambda s: s['ma_sv'])
        # Sinh viên tự đăng ký khi demo: khóa 67, chưa đạt CĐR Tin học, chưa có lịch đợt III; ưu tiên đã đạt Ngoại ngữ
        ten_nv = {nv['ten'] for nv in NHAN_VAT}                   # tránh trùng tên với sinh viên demo khác khi trình bày
        k67 = [s for s in cu if s.get('_nam') == 2022 and s['ma_sv'] not in self.dat_th and s['ma_sv'] not in lich_th
               and s['ma_sv'] not in nhan_vat and s.get('_ten') not in ten_nv]
        k67.sort(key=lambda s: (s['ma_sv'] not in self.dat_nn, s['ma_sv']))
        if not k67:
            raise Loi('Không tìm được sinh viên khóa 67 chưa đạt CĐR Tin học để demo đăng ký thi.')
        sv_demo = k67[0]
        self.sv_dang_ky_thi = sv_demo

        cho_th = [s for s in cu if s['ma_sv'] not in self.dat_th and s['ma_sv'] not in lich_th
                  and s['ma_sv'] not in nhan_vat and s is not sv_demo]
        if len(cho_th) < 12:
            cho_th += [s for s in self.khoa_sv(2024) if s['ma_sv'] not in self.dat_th and s['ma_sv'] not in lich_th][:12 - len(cho_th)]
        cho_nn = [s for s in cu if s['ma_sv'] not in self.dat_nn and s['ma_sv'] not in lich_nn
                  and s['ma_sv'] not in nhan_vat and s is not sv_demo]
        rnd.shuffle(cho_th)
        rnd.shuffle(cho_nn)
        # Ca bảo lưu để demo đối chiếu điểm đợt cũ (Đợt II 2026-2027 đã nhập điểm): một bạn Trắc nghiệm >= 25 (hợp lệ),
        # một bạn khai Thực hành < 25 (dưới điểm tối thiểu); một bạn khai đợt chưa có trong phần mềm (chưa có điểm)
        kq = getattr(self, 'kq_th_ii', {})
        truot = [s for s in cho_th if kq.get(s['ma_sv']) and kq[s['ma_sv']]['tong'] < 50 and not kq[s['ma_sv']].get('ghi_chu')]
        # thêm các bạn trượt đợt II còn lại (có thể đã có lịch đợt III) để chắc chắn có ca hợp lệ
        truot += [s for s in cu if s not in truot and s is not sv_demo and s['ma_sv'] not in nhan_vat
                  and kq.get(s['ma_sv']) and kq[s['ma_sv']]['tong'] < 50 and not kq[s['ma_sv']].get('ghi_chu')]
        hop_le = next((s for s in truot if kq[s['ma_sv']]['d1'] >= 20), None)
        duoi = next((s for s in truot if s is not hop_le and 0 < kq[s['ma_sv']]['d2'] < 20), None)
        for i, s in ((1, hop_le), (6, duoi)):
            if s is not None:
                if s in cho_th:
                    cho_th.remove(s)
                cho_th.insert(i, s)
        # Sinh viên tự đăng ký khi demo đã thi CĐR CNTT đợt II nhưng chưa đạt: Trắc nghiệm 28, Thực hành 14 -> khi chọn
        # "Bảo lưu một phần" form hiện điểm cũ để chọn đúng đợt, đúng phần
        dot_ii = self._tao_dot('DEMO-CNTT-II-2627', 'CDR_TH', 2, '2026-2027', '2026-11-14', '2026-11-15',
                               'Chuẩn đầu ra Công nghệ thông tin')
        r = dict(ma_sv=sv_demo['ma_sv'], ho=sv_demo['_ho'], ten=sv_demo['_ten'], d1=28, d2=14, tong=42, xl='Không đạt')
        self._nhap(dot_ii, 'diem', self._luu_file(self.file_kq(
            'HỘI ĐỒNG KIỂM TRA CHUẨN ĐẦU RA CÔNG NGHỆ THÔNG TIN NĂM HỌC 2026-2027',
            'KẾT QUẢ KIỂM TRA CHUẨN ĐẦU RA CÔNG NGHỆ THÔNG TIN ĐỢT II NĂM HỌC 2026-2027 (BỔ SUNG)', 'CNTT', [r]),
            'da_nap_07b_KQ_CDR_CNTT_Dot_II_2026-2027_bo_sung.xlsx'), 'KQ_CNTT.xlsx', 'cntt')
        tao = {'th': [], 'nn': []}
        ck = {}                                                   # id -> (nội dung CK, số tiền phải nộp)
        # Vị trí (trong danh sách tạo được) đăng ký bảo lưu: CNTT 1 đã nộp, 6 và 10 chờ nộp; Ngoại ngữ 4 chờ nộp
        bao_luu = {'th': {1: ('TN', 'Đợt II năm học 2026-2027' if hop_le else 'Đợt I năm học 2026-2027'),
                          6: ('TH', 'Đợt II năm học 2026-2027' if duoi else 'Đợt I năm học 2026-2027'),
                          10: ('TN', 'Đợt I năm học 2026-2027')},
                   'nn': {4: ('NOI', 'Đợt I năm học 2026-2027')}}

        def them(dot, nhom, s):
            phan, dot_bl = bao_luu[nhom].get(len(tao[nhom]), (None, ''))
            body = {'ma_sv': s['ma_sv'], 'ho_ten': s['ho_ten'], 'lop': s.get('lop') or '',
                    'khoa': f"K{s['_nam'] - 1955}", 'sinh_vien_id': s['id']}
            if phan:
                body.update(hinh_thuc='BAO_LUU', phan_bao_luu=phan, dot_bao_luu=dot_bl)
            try:
                x = self.post(dkt + f"dot/{dot['id']}/them/", json_body=body)
            except Loi:
                return None
            tao[nhom].append((x['id'], x['ma_dang_ky'], s))
            ck[x['id']] = (x['noi_dung_ck'], x['so_tien_phai_nop'])
            return x

        for s in cho_th[:12]:
            them(dot_th, 'th', s)
        for s in cho_nn[:8]:
            them(dot_nn, 'nn', s)

        def doi(items, tt, ly_do=''):
            if items:
                self.post(dkt + 'trang-thai/', json_body={'ids': [i for i, _, _ in items], 'trang_thai': tt, 'ly_do': ly_do})

        th, nn = tao['th'], tao['nn']
        doi(th[:6] + nn[:3], 'DA_DOI_SOAT')                       # đã nộp lệ phí (đã đối soát đợt trước)
        doi(th[5:6], 'CHO_HOAN_TIEN', 'Sinh viên hủy, đề nghị hoàn lệ phí')
        self.luu_manifest()

        # Sao kê mẫu (giống file tải từ ngân hàng) để demo đối soát trực tiếp
        def bo_dau(t):
            import unicodedata
            t = unicodedata.normalize('NFD', t.replace('Đ', 'D').replace('đ', 'd'))
            return ''.join(c for c in t if unicodedata.category(c) != 'Mn')

        cho_nop_th, cho_nop_nn = th[6:], nn[3:]
        dong = []
        for i, _, _ in cho_nop_th[:3]:                           # quét QR: app ngân hàng thêm tiền tố, giữ nội dung
            nd, tien = ck[i]                                      # (có 1 đăng ký bảo lưu: đúng 150.000 đồng)
            dong.append((tien, f"MBVCB.{rnd.randint(10**9, 10**10 - 1)}.{nd}.CT tu {rnd.randint(10**9, 10**10 - 1)}"))
        if cho_nop_nn:                                            # chuyển tay, cách bằng dấu cách như ví dụ trên form
            i, _, s = cho_nop_nn[0]
            dong.append((ck[i][1], f"{s['ma_sv']} {bo_dau(s['ho_ten'])} MS01"))
        if len(cho_nop_nn) > 1:                                   # bảo lưu ngoại ngữ, ghi đúng cú pháp MS03
            nd, tien = ck[cho_nop_nn[1][0]]
            dong.append((tien, nd))
        if len(cho_nop_nn) > 2:                                   # nội dung kiểu cũ có mã đăng ký vẫn khớp
            _, ma, s = cho_nop_nn[2]
            dong.append((250000, f"{ma} {s['ma_sv']}"))
        dong.append((250000, f"{sv_demo['ma_sv']}.{bo_dau(sv_demo['ho_ten'])}.MS02"))   # sinh viên tự đăng ký khi demo
        if len(cho_nop_th) > 3:                                   # thi đủ mà chuyển mức bảo lưu 150.000 -> thiếu tiền
            _, _, s = cho_nop_th[3]
            dong.append((150000, f"{s['ma_sv']}.{bo_dau(s['ho_ten'])}.MS04"))
        if th:                                                    # chuyển lần hai cho đăng ký đã nộp
            _, ma, s = th[0]
            dong.append((250000, f"{ma} {s['ma_sv']}"))
        dong += [(4500000, 'NOP HOC PHI HOC KY 2 NAM HOC 2026-2027'), (1200000, 'THANH TOAN HOP DONG BAO TRI MAY TINH')]
        rnd.shuffle(dong)
        wb = Workbook()
        ws = wb.active
        ws.title = 'SaoKe'
        ws.append(['SAO KÊ TÀI KHOẢN (DỮ LIỆU DEMO)'])
        ws.append(['Tài khoản: 1234567890 – TRUONG DAI HOC MO - DIA CHAT (DEMO)'])
        ws.append([])
        ws.append(['STT', 'Ngày giao dịch', 'Số tham chiếu', 'Ghi nợ', 'Ghi có', 'Mô tả'])
        for i, (tien, nd) in enumerate(dong, 1):
            ws.append([i, f'{2 + i % 8:02d}/01/2027', _so_tham_chieu(), None, tien, nd])
        for c, w in zip('ABCDEF', (6, 16, 18, 10, 12, 70)):
            ws.column_dimensions[c].width = w
        self._luu_file(wb, '1_SAO_KE_LE_PHI_THI_DEMO.xlsx')

        # Tài khoản cho sinh viên tự đăng ký khi demo
        u, _ = User.objects.get_or_create(username=sv_demo['ma_sv'])
        u.last_name, u.first_name = sv_demo['_ho'], sv_demo['_ten']
        u.email = f"{sv_demo['ma_sv']}@student.humg.edu.vn"
        u.is_active, u.is_staff, u.is_superuser = True, False, False
        u.set_password(PASSWORD)
        u.save()
        p, _ = UserProfile.objects.get_or_create(user=u)
        p.role, p.ma_sv = 'student', sv_demo['ma_sv']
        if hasattr(p, 'phai_doi_mat_khau'):
            p.phai_doi_mat_khau = False
        p.save()
        self.ghi('tai_khoan', u.username)
        getattr(self, 'tk_list', []).append((u.username, f"Sinh viên {sv_demo['ho_ten']} – tự đăng ký kiểm tra CĐR Tin học"))
        self.luu_manifest()
        nn_dat = 'đã đạt CĐR Ngoại ngữ' if sv_demo['ma_sv'] in self.dat_nn else 'chưa đạt CĐR Ngoại ngữ'
        self.ok(f"{dot_th['ma_dot']}: {len(th)} đăng ký (6 đã nộp, 1 chờ hoàn); {dot_nn['ma_dot']}: {len(nn)} đăng ký "
                f"(3 đã nộp). Lệ phí thi đủ 250.000 đồng, bảo lưu một phần 150.000 đồng ({sum(len(v) for v in bao_luu.values())} đăng ký, đối chiếu điểm đợt cũ), "
                f"hạn 17:00 26/02/2027. Sinh viên tự đăng ký khi demo: "
                f"{sv_demo['ma_sv']} {sv_demo['ho_ten']} (khóa 67, chưa đạt CĐR Tin học, {nn_dat}). "
                f"File sao kê mẫu: 1_SAO_KE_LE_PHI_THI_DEMO.xlsx ({len(dong)} giao dịch)")

    # ================================================================== XOÁ
    def xoa(self):
        mf = self.mf
        if not mf:
            self.stdout.write('Không có dữ liệu demo để xoá.')
            return
        dem = {}

        def xoa_url(nhom, url_fmt):
            for i in list(mf.get(nhom, [])):
                try:
                    self._req('DELETE', url_fmt.format(i), ok=(200, 204, 404))
                    mf[nhom].remove(i)
                    dem[nhom] = dem.get(nhom, 0) + 1
                except Loi as e:
                    self.stdout.write(self.style.WARNING(f'   Bỏ qua {nhom} #{i}: {e}'))

        # Dữ liệu gắn với sinh viên demo ở các service khác (kể cả bản ghi tạo thêm khi demo)
        sv_ids = set(mf.get('sinh_vien', []))
        for cc in self.get(CERT_SERVICE + 'chungchi/'):
            if cc.get('sinh_vien_id') in sv_ids and cc['id'] not in mf.get('chung_chi', []):
                self.ghi('chung_chi', cc['id'])
        for nhom, base in (('canh_bao', NOTIFICATION_SERVICE + 'canhbao/'), ('yeu_cau', NOTIFICATION_SERVICE + 'yeucau/')):
            try:
                for x in self.get(base):
                    if x.get('sinh_vien_id') in sv_ids:
                        self.ghi(nhom, x['id'])
            except Loi:
                pass
        xoa_url('chung_chi', CERT_SERVICE + 'chungchi/{}/')
        xoa_url('canh_bao', NOTIFICATION_SERVICE + 'canhbao/{}/')
        xoa_url('yeu_cau', NOTIFICATION_SERVICE + 'yeucau/{}/')
        xoa_url('thong_bao', NOTIFICATION_SERVICE + 'thongbao/{}/')
        xoa_url('dot_thi', EXAM_SERVICE + 'dotthi/{}/?xoa_dang_ky=1')   # kèm đăng ký dự thi, giao dịch lệ phí
        if mf.pop('tai_khoan_le_phi_demo', None):                     # chỉ xoá nếu chính lệnh demo đã điền
            try:
                self._req('PATCH', EXAM_SERVICE + 'dangkythi/tai-khoan/',
                          json={'ngan_hang_bin': '', 'so_tai_khoan': '', 'ten_tai_khoan': ''})
            except Loi as e:
                self.stdout.write(self.style.WARNING(f'   Không xoá được tài khoản nhận lệ phí demo: {e}'))
        xoa_url('lop', TRAINING_SERVICE + 'lop/{}/')
        xoa_url('ngay_nghi', DANGKY + 'ngay-nghi/{}/')
        xoa_url('dang_ky_bd', DANGKY + 'bd/dang-ky/{}/')       # đăng ký đang trong đợt phân lớp: xoá đợt đó trước
        for i in mf.get('dot_dang_ky', []):          # đợt đang mở phải đóng trước khi xoá
            try:
                self._req('DELETE', DANGKY + f'dot/{i}/', ok=(200, 204, 404))
            except Loi:
                self.post(DANGKY + f'dot/{i}/mo-dong/', json_body={})
        xoa_url('dot_dang_ky', DANGKY + 'dot/{}/')
        xoa_url('dot_xet', STUDENT_SERVICE + 'cdr/dot-xet/{}/')
        if mf.pop('dot_xet_da_chot', None):
            self.stdout.write('   Giữ lại danh sách đã chốt gửi Phòng ĐT (đã chốt thì không xoá, đúng quy định lưu lịch sử); '
                              'lần nạp sau dùng lại danh sách này.')
        xoa_url('slider', CMS_SERVICE + 'slider/{}/')
        xoa_url('bai_viet', CMS_SERVICE + 'baiviet/{}/')
        xoa_url('van_ban', CMS_SERVICE + 'van-ban/{}/')
        xoa_url('anh', CMS_SERVICE + 'anh-tai-len/{}/')
        xoa_url('danh_muc_cms', CMS_SERVICE + 'danhmuc/{}/')
        xoa_url('sinh_vien', STUDENT_SERVICE + 'sinhvien/{}/')
        users = User.objects.filter(username__in=mf.get('tai_khoan', []))
        n = users.count()
        users.delete()
        mf['tai_khoan'] = []
        con = {k: len(v) for k, v in mf.items() if isinstance(v, list) and v}
        if con:
            mf.pop('da_nap', None)
            self.luu_manifest()
            self.stdout.write(self.style.WARNING(f'Còn lại chưa xoá được: {con} (vd. đợt rà soát đã chốt thì giữ lịch sử).'))
        else:
            MANIFEST.unlink(missing_ok=True)
        tong = ', '.join(f'{k}: {v}' for k, v in dem.items())
        self.stdout.write(self.style.SUCCESS(f'Đã xoá dữ liệu demo – {tong}; tài khoản: {n}.'))
        self.lam_moi()
