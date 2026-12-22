"""Ẩn các mục danh mục cũ (nạp lần đầu) đã được thay bằng các mức chi tiết theo Phụ lục 2 QĐ 1763.
Mục cũ đã có chứng chỉ sinh viên nộp thì giữ lại để không làm mất kết quả, chỉ gắn phạm vi khóa và căn cứ."""
from django.db import migrations

CU = {
    'IELTS': {},
    'VSTEP': {},
    'TOEIC': {'khoa_den': 68, 'can_cu': 'Mục cũ – TOEIC Nghe–Đọc chỉ dùng cho khóa trước K69 (QĐ 2323 Điều 2)'},
}


def run(apps, schema_editor):
    DanhMuc = apps.get_model('certificates', 'DanhMucChungChi')
    ChungChi = apps.get_model('certificates', 'ChungChi')
    for ma, sua in CU.items():
        dm = DanhMuc.objects.filter(ma_danh_muc=ma).first()
        if not dm:
            continue
        if not ChungChi.objects.filter(danh_muc=dm).exists():
            dm.is_active = False
            dm.save(update_fields=['is_active'])
        elif sua:
            for k, v in sua.items():
                setattr(dm, k, v)
            dm.save(update_fields=list(sua))


class Migration(migrations.Migration):
    dependencies = [('certificates', '0006_dong_bo_qd1763')]
    operations = [migrations.RunPython(run, migrations.RunPython.noop)]
