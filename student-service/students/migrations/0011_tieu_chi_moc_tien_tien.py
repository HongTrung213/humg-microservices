"""
Theo trả lời khảo sát nghiệp vụ lần 1 (đã hỏi ý kiến chuyên môn):
- A1 / E1: CLC bậc 3 khi nhận ĐA/KL (QĐ 2323 Đ2.1), bậc 4 khi công nhận tốt nghiệp.
- A2: CT tiên tiến chỉ nhận chứng chỉ trong danh sách "tương đương" (bậc 4), không tính kỳ kiểm tra của Trung tâm.
"""
from django.db import migrations


def capnhat(apps, schema_editor):
    T = apps.get_model('students', 'TieuChiCDR')
    T.objects.filter(chuong_trinh='CLC').update(
        bac_ngoai_ngu_moc_dakl=3,
        ghi_chu='QĐ 1164 Điều 2 (TT 23/2014/TT-BGDĐT), QĐ 2323 Đ2.1: bậc 3/6 khi nhận ĐA/KL (từ K69); '
                'bậc 4/6 khi công nhận tốt nghiệp (mọi khóa).')
    T.objects.filter(chuong_trinh='TIEN_TIEN').update(
        tinh_ky_thi_trung_tam=False, chi_chung_chi_tien_tien=True,
        ghi_chu='QĐ 1164 Điều 2 (sửa đổi QĐ 2323): IELTS ≥ 5.5; TOEIC (L&R) ≥ 660; TOEFL ITP ≥ 550; TOEFL iBT ≥ 65 '
                'hoặc chứng chỉ tương đương bậc 4 trong danh sách (LanguageCert Academic, OTE, VEPT, TOEIC 4 kỹ năng, '
                'APTIS, PEIC, PTE Academic, VSTEP, Cambridge). Không tính kỳ kiểm tra CĐR của Trung tâm.')


def hoan_tac(apps, schema_editor):
    T = apps.get_model('students', 'TieuChiCDR')
    T.objects.filter(chuong_trinh='CLC').update(bac_ngoai_ngu_moc_dakl=None)
    T.objects.filter(chuong_trinh='TIEN_TIEN').update(tinh_ky_thi_trung_tam=True, chi_chung_chi_tien_tien=False)


class Migration(migrations.Migration):
    dependencies = [('students', '0010_dot_xet_cdr_moc')]
    operations = [migrations.RunPython(capnhat, hoan_tac)]
