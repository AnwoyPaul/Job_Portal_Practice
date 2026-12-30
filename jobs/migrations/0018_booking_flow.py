from django.db import migrations, models


def mark_booked(apps, schema_editor):
    # services that already have a confirmed booking are not open
    Job = apps.get_model('jobs', 'Job')
    Application = apps.get_model('jobs', 'Application')
    booked = Application.objects.filter(status='booked').values('job_id')
    Job.objects.filter(pk__in=booked).update(status='booked')


class Migration(migrations.Migration):

    dependencies = [('jobs', '0017_service_review')]

    operations = [
        migrations.AddField(
            'job', 'status',
            models.CharField(choices=[('open', 'Open'), ('pending', 'Pending'), ('booked', 'Booked'), ('done', 'Done')], default='open', max_length=10)),
        migrations.AddField('application', 'scheduled_for', models.DateTimeField(blank=True, null=True)),
        migrations.AlterField(
            'application', 'status',
            models.CharField(choices=[('cart', 'In cart'), ('pending', 'Pending'), ('booked', 'Booked'), ('completed', 'Completed'), ('cancelled', 'Declined or cancelled')], default='cart', max_length=10)),
        migrations.RemoveConstraint('application', 'unique_job_application'),
        migrations.AddConstraint(
            'application',
            models.UniqueConstraint(condition=models.Q(('status__in', ['cart', 'pending', 'booked'])), fields=('job', 'applicant'), name='unique_active_application')),
        migrations.RunPython(mark_booked, migrations.RunPython.noop),
    ]
    