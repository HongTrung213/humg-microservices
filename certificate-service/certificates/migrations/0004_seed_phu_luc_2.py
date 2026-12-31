from django.db import migrations

# Phụ lục 2 – QĐ 2323/QĐ-MĐC: bảng tham chiếu chứng chỉ ngoại ngữ quốc tế với KNLNN 6 bậc
# (ma, ten, bac). Chứng chỉ không ghi thời hạn được công nhận 60 tháng kể từ ngày cấp;
# không công nhận hình thức thi tại nhà (Home Edition).
NGOAI_NGU = [
    ('VSTEP-B1', 'VSTEP bậc 3 (4.0–5.5)', 3), ('VSTEP-B2', 'VSTEP bậc 4 (6.0–8.0)', 4), ('VSTEP-C1', 'VSTEP bậc 5 (8.5–10)', 5),
    ('IELTS-4.0', 'IELTS 4.0–5.0', 3), ('IELTS-5.5', 'IELTS 5.5–6.5', 4), ('IELTS-7.0', 'IELTS 7.0–7.5', 5), ('IELTS-8.0', 'IELTS 8.0–9.0', 6),
    ('TOEIC-450', 'TOEIC 4 kỹ năng (L&R 450, S&W 190)', 3), ('TOEIC-600', 'TOEIC 4 kỹ năng (L&R 600, S&W 270)', 4),
    ('TOEIC-850', 'TOEIC 4 kỹ năng (L&R 850, S&W 330)', 5), ('TOEIC-910', 'TOEIC 4 kỹ năng (L&R 910+, S&W 380+)', 6),
    ('ITP-450', 'TOEFL ITP 450', 3), ('ITP-500', 'TOEFL ITP 500', 4), ('ITP-590', 'TOEFL ITP 590', 5), ('ITP-650', 'TOEFL ITP 650+', 6),
    ('IBT-42', 'TOEFL iBT 42–71', 3), ('IBT-72', 'TOEFL iBT 72–94', 4), ('IBT-95', 'TOEFL iBT 95–113', 5), ('IBT-114', 'TOEFL iBT 114–120', 6),
    ('APTIS-B1', 'APTIS ESOL B1', 3), ('APTIS-B2', 'APTIS ESOL B2', 4), ('APTIS-C1', 'APTIS ESOL C1', 5), ('APTIS-C2', 'APTIS ESOL C2', 6),
    ('PEIC-L2', 'PEIC Level 2', 3), ('PEIC-L3', 'PEIC Level 3', 4), ('PEIC-L4', 'PEIC Level 4', 5), ('PEIC-L5', 'PEIC Level 5', 6),
    ('PTE-43', 'PTE Academic 43–58', 3), ('PTE-59', 'PTE Academic 59–75', 4), ('PTE-76', 'PTE Academic 76–84', 5), ('PTE-85', 'PTE Academic 85–90', 6),
    ('CAM-140', 'Cambridge English 140–159 (PET)', 3), ('CAM-160', 'Cambridge English 160–179 (FCE)', 4),
    ('CAM-180', 'Cambridge English 180–199 (CAE)', 5), ('CAM-200', 'Cambridge English 200–230 (CPE)', 6),
]
TIN_HOC = [
    ('UDCNTT-CB', 'Chứng chỉ Ứng dụng CNTT cơ bản (TT 03/2014/TT-BTTTT)', 1),
    ('UDCNTT-NC', 'Chứng chỉ Ứng dụng CNTT nâng cao', 2),
    ('MOS', 'Microsoft Office Specialist (MOS)', 1),
    ('IC3', 'IC3 Digital Literacy', 1),
    ('ICDL', 'ICDL / ECDL', 1),
]


def seed(apps, schema_editor):
    DM = apps.get_model('certificates', 'DanhMucChungChi')
    for ma, ten, bac in NGOAI_NGU:
        DM.objects.get_or_create(ma_danh_muc=ma, defaults={'ten_danh_muc': ten, 'loai': 'NGOAI_NGU', 'bac': bac})
    for ma, ten, bac in TIN_HOC:
        DM.objects.get_or_create(ma_danh_muc=ma, defaults={'ten_danh_muc': ten, 'loai': 'TIN_HOC', 'bac': bac})


class Migration(migrations.Migration):
    dependencies = [('certificates', '0003_convert_loai_trang_thai_values')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
