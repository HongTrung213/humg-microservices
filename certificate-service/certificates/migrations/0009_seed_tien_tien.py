"""
Danh sách chứng chỉ "tương đương" cho CT tiên tiến (trả lời khảo sát A2): IELTS, LanguageCert Academic, OTE, VEPT,
TOEIC 4 kỹ năng, TOEFL ITP, TOEFL iBT, APTIS, PEIC, PTE Academic, VSTEP, Cambridge.
Bậc vẫn phải đạt 4 (VEPT theo QĐ 1763 tối đa bậc 3 nên thực tế không đủ).
"""
from django.db import migrations

NHOM_TIEN_TIEN = ['IELTS', 'LANGUAGECERT_ACADEMIC', 'OTE', 'VEPT', 'TOEIC', 'TOEFL_ITP', 'TOEFL_IBT',
                  'APTIS', 'PEIC', 'PTE', 'VSTEP', 'CAMBRIDGE']


def danh_dau(apps, schema_editor):
    D = apps.get_model('certificates', 'DanhMucChungChi')
    D.objects.filter(loai='NGOAI_NGU', nhom__in=NHOM_TIEN_TIEN).exclude(
        ma_danh_muc__startswith='TOEIC2').update(dung_cho_tien_tien=True)


def bo_danh_dau(apps, schema_editor):
    apps.get_model('certificates', 'DanhMucChungChi').objects.update(dung_cho_tien_tien=False)


class Migration(migrations.Migration):
    dependencies = [('certificates', '0008_danh_muc_tien_tien')]
    operations = [migrations.RunPython(danh_dau, bo_danh_dau)]
