from django.db import migrations

# QĐ 2323/QĐ-MĐC ngày 09/10/2025 – chuẩn đầu ra ngoại ngữ theo đối tượng
TIEU_CHI = [
    dict(ten='Đại trà – Bậc 3', chuong_trinh='DAI_TRA', loai_nganh='', bac_ngoai_ngu=3,
         ghi_chu='Sinh viên chương trình chuẩn: bậc 3/6 KNLNN (B1) hoặc tương đương, đạt Chuẩn kỹ năng CNTT cơ bản.'),
    dict(ten='Chất lượng cao – Bậc 4', chuong_trinh='CLC', loai_nganh='', bac_ngoai_ngu=4,
         ghi_chu='Chương trình chất lượng cao: bậc 4/6 (B2) hoặc tương đương.'),
    dict(ten='Tiên tiến – Bậc 4 (IELTS 5.5)', chuong_trinh='TIEN_TIEN', loai_nganh='', bac_ngoai_ngu=4,
         ghi_chu='Chương trình tiên tiến: IELTS 5.5 / TOEIC 660 / TOEFL ITP 550 / TOEFL iBT 65 trở lên.'),
    dict(ten='Ngành Ngôn ngữ Anh – Bậc 5', chuong_trinh='', loai_nganh='NGON_NGU_ANH', bac_ngoai_ngu=5,
         ghi_chu='Ngoại ngữ chính bậc 5/6 (C1).'),
    dict(ten='Ngành Ngôn ngữ Trung Quốc – Bậc 5', chuong_trinh='', loai_nganh='NGON_NGU_TRUNG', bac_ngoai_ngu=5,
         ghi_chu='Ngoại ngữ chính bậc 5/6 (C1).'),
]


def seed(apps, schema_editor):
    TieuChiCDR = apps.get_model('students', 'TieuChiCDR')
    if TieuChiCDR.objects.exists():
        return
    for tc in TIEU_CHI:
        TieuChiCDR.objects.create(yeu_cau_tin_hoc=True, hieu_luc_thang=60, is_active=True, **tc)


class Migration(migrations.Migration):
    dependencies = [('students', '0005_cdr_tieu_chi_canh_bao')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
