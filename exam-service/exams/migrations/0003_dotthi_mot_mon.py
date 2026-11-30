from django.db import migrations, models


def tin_chi_sang_tdnn(apps, schema_editor):
    DotThi = apps.get_model('exams', 'DotThi')
    DotThi.objects.filter(loai='TIN_CHI').update(loai='TDNN')


class Migration(migrations.Migration):
    """Mỗi đợt thi một môn: thêm đợt số, năm học, thi thử; đổi mã loại TIN_CHI -> TDNN."""

    dependencies = [
        ('exams', '0002_remove_lichsuthi_dat_remove_lichsuthi_diem_and_more'),
    ]

    operations = [
        migrations.AlterModelOptions(name='dotthi', options={'ordering': ['-ngay_bat_dau', '-id']}),
        migrations.AlterField(
            model_name='dotthi', name='loai',
            field=models.CharField(choices=[('CDR_TH', 'Chuẩn đầu ra Công nghệ thông tin'), ('CDR_NN', 'Chuẩn đầu ra Ngoại ngữ'), ('TDNN', 'Trình độ ngoại ngữ')], max_length=20, verbose_name='Môn thi'),
        ),
        migrations.AddField(model_name='dotthi', name='so_dot', field=models.PositiveSmallIntegerField(blank=True, null=True, verbose_name='Đợt số')),
        migrations.AddField(model_name='dotthi', name='nam_hoc', field=models.CharField(blank=True, default='', max_length=9, verbose_name='Năm học')),
        migrations.AddField(model_name='dotthi', name='thi_thu', field=models.BooleanField(default=False, verbose_name='Thi thử')),
        migrations.AlterField(model_name='dotthi', name='diem_chuan_ngoai_ngu', field=models.FloatField(default=90.0)),
        migrations.AlterField(model_name='dotthi', name='diem_chuan_tin_hoc', field=models.FloatField(default=50.0)),
        migrations.AlterField(
            model_name='lichsuthi', name='mon_thi',
            field=models.CharField(choices=[('TA_DAU_VAO', 'Trình độ ngoại ngữ (TĐNN)'), ('CDR_NGOAI_NGU', 'Chuẩn đầu ra Ngoại ngữ'), ('CDR_TIN_HOC', 'Chuẩn đầu ra CNTT')], default='CDR_NGOAI_NGU', max_length=20),
        ),
        migrations.RunPython(tin_chi_sang_tdnn, migrations.RunPython.noop),
    ]
