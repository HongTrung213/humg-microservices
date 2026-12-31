"""
Đồng bộ danh mục chứng chỉ theo:
- QĐ 1763/QĐ-MĐC (2026) – Phụ lục 2: bảng quy đổi chứng chỉ tiếng Anh (bổ sung LanguageCert, OTE, VEPT, Linguaskill)
- QĐ 1164/QĐ-MĐC (2021) – Phụ lục 3: HSK, TOPIK, JLPT; Điều 4: chứng chỉ CNTT được công nhận
- QĐ 2323/QĐ-MĐC (2025) – Điều 2: TOEIC 4 kỹ năng áp dụng từ khóa 69
"""
from datetime import date

from django.db import migrations

QD1763 = 'QĐ 1763/2026 – Phụ lục 2'
LC_OTE = date(2026, 5, 29)      # QĐ 1429, 1430/QĐ-BGDĐT
VEPT = date(2026, 1, 15)        # QĐ 58/QĐ-BGDĐT

# (mã, tên, bậc, nhóm, ngôn ngữ, mức, công nhận từ, khóa từ, khóa đến, vô thời hạn, căn cứ)
NN = []


def add(ma, ten, bac, nhom, nguong, ngon_ngu='Anh', tu=None, khoa_tu=None, khoa_den=None, vo_han=False, can_cu=QD1763):
    NN.append((ma, ten, bac, nhom, ngon_ngu, nguong, tu, khoa_tu, khoa_den, vo_han, can_cu))


for bac, r in zip((3, 4, 5, 6), ('4.0–5.0', '5.5–6.5', '7.0–8.0', '8.5–9.0')):
    add(f'IELTS-{r[:3]}', f'IELTS {r}', bac, 'IELTS', r)
for bac, ten, ac in zip((3, 4, 5, 6), ('B1 Achiever', 'B2 Communicator', 'C1 Expert', 'C2 Mastery'),
                        ('40–59', '60–74', '75–89', '90–100')):
    add(f'LC-ESOL-B{bac}', f'LanguageCert International ESOL {ten}', bac, 'LANGUAGECERT', ten, tu=LC_OTE)
    add(f'LC-ACAD-B{bac}', f'LanguageCert Academic {ac}', bac, 'LANGUAGECERT_ACADEMIC', ac, tu=LC_OTE)
add('OTE-B3', 'Oxford Test of English (OTE) 81–110', 3, 'OTE', '81–110', tu=LC_OTE)
add('OTE-B4', 'Oxford Test of English (OTE) 111–140', 4, 'OTE', '111–140', tu=LC_OTE)
add('OTE-ADV-B4', 'OTE Advanced 111–140', 4, 'OTE_ADVANCED', '111–140', tu=LC_OTE)
add('OTE-ADV-B5', 'OTE Advanced 141–170', 5, 'OTE_ADVANCED', '141–170', tu=LC_OTE)
add('VEPT-B3', 'Versant English Placement Test (VEPT) từ 43 điểm', 3, 'VEPT', '43–66: bậc 3; từ 67: dùng thay bậc 3', tu=VEPT)
for bac, lr, sw in zip((3, 4, 5, 6), ('450', '600', '850', '910'), ('190', '270', '330', '380')):
    add(f'TOEIC-{lr}', f'TOEIC 4 kỹ năng (L&R {lr}{"+" if bac == 6 else ""}, S&W {sw}{"+" if bac == 6 else ""})', bac, 'TOEIC',
        f'L&R ≥ {lr}, S&W ≥ {sw}')
    add(f'TOEIC2-{lr}', f'TOEIC Nghe – Đọc (L&R {lr}{"+" if bac == 6 else ""}) – chỉ khóa trước K69', bac, 'TOEIC',
        f'L&R ≥ {lr}', khoa_den=68, can_cu='QĐ 2323/2025 Điều 2 (TOEIC 4 kỹ năng từ K69)')
for bac, v in zip((3, 4, 5, 6), ('450', '500', '590', '650')):
    add(f'ITP-{v}', f'TOEFL ITP {v}{"+" if bac == 6 else ""}', bac, 'TOEFL_ITP', f'≥ {v}')
for bac, v in zip((3, 4, 5, 6), ('42–71', '72–94', '95–113', '114–120')):
    add(f'IBT-{v.split("–")[0]}', f'TOEFL iBT {v}', bac, 'TOEFL_IBT', v)
for bac, v in zip((3, 4, 5, 6), ('B1', 'B2', 'C1', 'C2')):
    add(f'APTIS-{v}', f'APTIS / APTIS ESOL {v}', bac, 'APTIS', v)
for bac, v in zip((3, 4, 5, 6), ('2', '3', '4', '5')):
    add(f'PEIC-L{v}', f'PEIC Level {v}', bac, 'PEIC', f'Level {v}')
for bac, v in zip((3, 4, 5, 6), ('43–58', '59–75', '76–84', '85–90')):
    add(f'PTE-{v.split("–")[0]}', f'PTE Academic {v}', bac, 'PTE', v)
for bac, v in zip((3, 4, 5), ('4.0–5.5', '6.0–8.0', '8.5–10')):
    add(f'VSTEP-{("B1", "B2", "C1")[bac - 3]}', f'VSTEP {v} (bậc {bac})', bac, 'VSTEP', v)
for bac, v, ten in zip((3, 4, 5, 6), ('140–159', '160–179', '180–199', '200–230'),
                       ('B1 Preliminary (PET) / B1 Business Preliminary', 'B2 First (FCE) / B2 Business Vantage',
                        'C1 Advanced (CAE) / C1 Business Higher', 'C2 Proficiency (CPE)')):
    add(f'CAM-{v[:3]}', f'Cambridge English {ten} {v}', bac, 'CAMBRIDGE', v)
for bac, v in zip((3, 4, 5), ('140–159', '160–179', '180+')):
    add(f'LSKILL-{v[:3]}', f'Linguaskill {v}', bac, 'LINGUASKILL', v)
P3 = 'QĐ 1164/2021 – Phụ lục 3'
for bac, v in zip((3, 4, 5, 6), ('3', '4', '5', '6')):
    add(f'HSK-{v}', f'HSK cấp {v}', bac, 'HSK', f'Cấp {v}', ngon_ngu='Trung', can_cu=P3)
for bac, v in zip((3, 4, 5, 6), ('120', '150', '190', '230')):
    add(f'TOPIK-{v}', f'TOPIK II ({v})', bac, 'TOPIK', f'TOPIK II ≥ {v}', ngon_ngu='Han', can_cu=P3)
for bac, v in zip((3, 4, 5, 6), ('N4', 'N3', 'N2', 'N1')):
    add(f'JLPT-{v}', f'JLPT {v}', bac, 'JLPT', v, ngon_ngu='Nhat', can_cu=P3)
add('BANG-CN-ANH', 'Bằng cử nhân ngoại ngữ – tiếng Anh', 5, 'VAN_BANG', 'Được xem là bậc 5', vo_han=True,
    can_cu='QĐ 1164 Điều 5 khoản 1 (sửa đổi QĐ 1763)')
add('BANG-CN-TRUNG', 'Bằng cử nhân ngoại ngữ – tiếng Trung', 5, 'VAN_BANG', 'Được xem là bậc 5', ngon_ngu='Trung', vo_han=True,
    can_cu='QĐ 1164 Điều 5 khoản 1 (sửa đổi QĐ 1763)')
add('BANG-CD-NNA', 'Bằng tốt nghiệp cao đẳng ngành Ngôn ngữ Anh', 3, 'VAN_BANG', 'Miễn kiểm tra CĐR ngoại ngữ', vo_han=True,
    can_cu='QĐ 1164 Điều 5 khoản 2 (sửa đổi QĐ 2323)')

D4 = 'QĐ 1164/2021 – Điều 4 khoản 1'
TH = [
    ('MOS', 'MOS (Master / Expert / Specialist đủ 3/5 môn: Word, Excel, PowerPoint, Access, Outlook)', 'MOS', 'Specialist ≥ 3/5 môn', False),
    ('IC3', 'IC3 (đủ 3 mô-đun)', 'IC3', '3 mô-đun', False),
    ('ICDL', 'ICDL Profile Certificate (5 mô-đun: Computer Essentials, Online Essentials, Word Processing, '
             'Spreadsheets, Presentation)', 'ICDL', '5 mô-đun', False),
    ('FE', 'FE – Chuẩn kỹ năng cơ bản của kỹ sư CNTT Nhật Bản', 'FE', '', False),
    ('IT-PASSPORT', 'IT Passport (Hộ chiếu CNTT Nhật Bản)', 'IT_PASSPORT', '', False),
    ('UDCNTT-CB', 'Ứng dụng CNTT cơ bản (TT 03/2014/TT-BTTTT) do Trường ĐH Mỏ - Địa chất cấp', 'UDCNTT', 'Do Trường cấp', False),
    ('BANG-CNTT', 'Bằng tốt nghiệp trung cấp / cao đẳng / đại học ngành Công nghệ thông tin', 'VAN_BANG', '', True),
]
TAT = ['IELTS-8.0', 'UDCNTT-NC']       # không còn đúng quy định


def sync(apps, schema_editor):
    DM = apps.get_model('certificates', 'DanhMucChungChi')
    CC = apps.get_model('certificates', 'ChungChi')
    for i, (ma, ten, bac, nhom, nn, nguong, tu, k_tu, k_den, vo_han, can_cu) in enumerate(NN):
        DM.objects.update_or_create(ma_danh_muc=ma, defaults=dict(
            ten_danh_muc=ten, loai='NGOAI_NGU', bac=bac, nhom=nhom, ngon_ngu=nn, nguong=nguong, cong_nhan_tu=tu,
            khoa_tu=k_tu, khoa_den=k_den, vo_thoi_han=vo_han, can_cu=can_cu, is_active=True, thu_tu=10 + i))
    for i, (ma, ten, nhom, nguong, vo_han) in enumerate(TH):
        DM.objects.update_or_create(ma_danh_muc=ma, defaults=dict(
            ten_danh_muc=ten, loai='TIN_HOC', bac=1, nhom=nhom, ngon_ngu='', nguong=nguong, vo_thoi_han=vo_han,
            can_cu=D4, is_active=True, thu_tu=500 + i))
    DM.objects.filter(ma_danh_muc__in=TAT).update(is_active=False, can_cu='Không còn trong quy định hiện hành')
    # danh mục cũ nhập tay: gắn nhóm để so ngưỡng điểm
    for dm in DM.objects.filter(nhom=''):
        up = dm.ten_danh_muc.upper()
        for key, nhom in (('IELTS', 'IELTS'), ('TOEIC', 'TOEIC'), ('ITP', 'TOEFL_ITP'), ('IBT', 'TOEFL_IBT'),
                          ('VSTEP', 'VSTEP'), ('MOS', 'MOS'), ('IC3', 'IC3'), ('ICDL', 'ICDL')):
            if key in up:
                dm.nhom = nhom
                dm.save(update_fields=['nhom'])
                break
    # chứng chỉ đã duyệt trước QĐ 1763: ghi nhận là đã đối chiếu bản gốc
    CC.objects.filter(trang_thai='DAT', hinh_thuc_xac_thuc='').update(hinh_thuc_xac_thuc='DOI_CHIEU', da_xet_duyet=True)


class Migration(migrations.Migration):
    dependencies = [('certificates', '0005_danh_muc_xac_thuc_qd1763')]
    operations = [migrations.RunPython(sync, migrations.RunPython.noop)]
