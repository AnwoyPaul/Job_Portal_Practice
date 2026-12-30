from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('jobs', '0016_private_nid_documents')]

    operations = [
        migrations.AddField(
            model_name='job',
            name='review_status',
            field=models.CharField(choices=[('pending', 'Waiting for review'), ('approved', 'Approved'), ('rejected', 'Rejected')], default='approved', max_length=10),
        ),
        migrations.AddField(
            model_name='job',
            name='review_reason',
            field=models.CharField(blank=True, max_length=300),
        ),
    ]
    