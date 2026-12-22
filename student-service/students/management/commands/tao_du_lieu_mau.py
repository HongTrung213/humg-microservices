"""
Tạo / xoá DỮ LIỆU MẪU sinh viên để thử nghiệm (đánh dấu du_lieu_mau=True, MSSV đầu 99).

  python manage.py tao_du_lieu_mau --so-luong 200        # tạo
  python manage.py tao_du_lieu_mau --xoa                 # xoá toàn bộ dữ liệu mẫu

Email trường dạng <MSSV>@student.humg.edu.vn -> có thể đăng nhập thử bằng Microsoft 365
nếu tạo tài khoản thật tương ứng trong tenant thử nghiệm.
"""
import random

from django.core.management.base import BaseCommand

from students.models import Khoa, NganhDaoTao, SinhVien

HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ', 'Đặng', 'Bùi', 'Đỗ', 'Ngô']
DEM = ['Văn', 'Thị', 'Minh', 'Đức', 'Thu', 'Hồng', 'Quang', 'Ngọc', 'Thanh', 'Hải']
TEN = ['An', 'Bình', 'Chi', 'Dũng', 'Giang', 'Hà', 'Huy', 'Lan', 'Long', 'Mai', 'Nam', 'Phong', 'Quân', 'Trang', 'Tú']


class Command(BaseCommand):
    help = 'Tạo hoặc xoá dữ liệu mẫu sinh viên (đánh dấu du_lieu_mau)'

    def add_arguments(self, parser):
        parser.add_argument('--so-luong', type=int, default=100)
        parser.add_argument('--xoa', action='store_true')
        parser.add_argument('--seed', type=int, default=2026)

    def handle(self, *args, **o):
        if o['xoa']:
            n, _ = SinhVien.objects.filter(du_lieu_mau=True).delete()
            self.stdout.write(self.style.SUCCESS(f'Đã xoá {n} bản ghi dữ liệu mẫu.'))
            return
        rnd = random.Random(o['seed'])
        khoas = list(Khoa.objects.all()) or [Khoa.objects.create(ma_khoa='MAU', ten_khoa='Khoa mẫu')]
        nganhs = list(NganhDaoTao.objects.all())
        tao = 0
        for i in range(o['so_luong']):
            nam = rnd.choice([2021, 2022, 2023, 2024, 2025])
            mssv = f'99{str(nam)[-2:]}{i:06d}'
            if SinhVien.objects.filter(ma_sv=mssv).exists():
                continue
            k = rnd.choice(khoas)
            nganh = rnd.choice([n for n in nganhs if n.khoa_id == k.id] or [None])
            SinhVien.objects.create(
                ma_sv=mssv, ho_ten=f'{rnd.choice(HO)} {rnd.choice(DEM)} {rnd.choice(TEN)}',
                gioi_tinh=rnd.choice(['Nam', 'Nữ']), email_truong=f'{mssv}@student.humg.edu.vn',
                khoa=k, nganh=nganh, khoa_hoc=f'K{nam - 1955}', nam_nhap_hoc=nam,
                lop=f'MAU{nam - 1955}{rnd.choice("ABC")}', chuong_trinh=rnd.choice(['DAI_TRA'] * 8 + ['CLC', 'TIEN_TIEN']),
                du_lieu_mau=True,
            )
            tao += 1
        self.stdout.write(self.style.SUCCESS(f'Đã tạo {tao} sinh viên mẫu (MSSV đầu 99, du_lieu_mau=True).'))
