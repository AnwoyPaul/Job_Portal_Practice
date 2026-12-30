from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('accounts', '0006_add_staff_role')]

    operations = [
        migrations.AddField('profile', 'bio', models.TextField(blank=True, max_length=500)),
        migrations.AddField('profile', 'languages', models.CharField(blank=True, max_length=120)),
        migrations.AddField('profile', 'experience_years', models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField('profile', 'work_days', models.CharField(blank=True, max_length=30)),
        migrations.AddField('profile', 'work_from', models.TimeField(blank=True, null=True)),
        migrations.AddField('profile', 'work_to', models.TimeField(blank=True, null=True)),
    ]
    