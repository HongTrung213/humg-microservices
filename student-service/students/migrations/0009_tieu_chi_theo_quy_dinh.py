from django.db import migrations

NGUONG_TIEN_TIEN = {'IELTS': 5.5, 'TOEIC': 660, 'TOEFL_ITP': 550, 'TOEFL_IBT': 65}


def capnhat(apps, schema_editor):
    T = apps.get_model('students', 'TieuChiCDR')
    T.objects.filter(chuong_trinh='TIEN_TIEN').update(
        nguong_chung_chi=NGUONG_TIEN_TIEN,
        ghi_chu='QĐ 1164 Điều 2 (sửa đổi QĐ 2323): có một trong các chứng chỉ IELTS ≥ 5.5; TOEIC (L&R) ≥ 660; '
                'TOEFL ITP ≥ 550; TOEFL iBT ≥ 65 hoặc tương đương (bậc 4).')
    T.objects.filter(loai_nganh='NGON_NGU_ANH').update(
        ngon_ngu_yeu_cau='Anh', ghi_chu='QĐ 2323 – Điều 2 khoản 4: bậc 5 ngoại ngữ của ngành đào tạo (tiếng Anh).')
    T.objects.filter(loai_nganh='NGON_NGU_TRUNG').update(
        ngon_ngu_yeu_cau='Trung', ghi_chu='QĐ 2323 – Điều 2 khoản 4: bậc 5 ngoại ngữ của ngành đào tạo (tiếng Trung).')
    T.objects.filter(chuong_trinh='DAI_TRA', loai_nganh='').update(
        ghi_chu='QĐ 1164 Điều 2 (sửa đổi QĐ 2323): bậc 3/6 trước khi nhận Đồ án/Khóa luận (từ K69); '
                'chuẩn kỹ năng sử dụng CNTT cơ bản (TT 03/2014/TT-BTTTT).')
    T.objects.filter(chuong_trinh='CLC').update(ghi_chu='QĐ 1164 Điều 2 (TT 23/2014/TT-BGDĐT): bậc 4/6.')


class Migration(migrations.Migration):
    dependencies = [('students', '0008_tieu_chi_ngon_ngu_nguong')]
    operations = [migrations.RunPython(capnhat, migrations.RunPython.noop)]
