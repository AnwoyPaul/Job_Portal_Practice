from django.db import migrations, models


def copy_old_category(apps, schema_editor):
    """Jobs that already had ONE category keep it in the new many-to-many list."""
    Job = apps.get_model('jobs', 'Job')
    for job in Job.objects.exclude(category=None):
        job.categories.add(job.category)


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0010_default_categories'),
    ]

    operations = [
        # 1. free the name "jobs" (the old single field and the new list cannot both use it)
        migrations.AlterField(
            model_name='job',
            name='category',
            field=models.ForeignKey(blank=True, null=True, on_delete=models.deletion.PROTECT,
                                    related_name='+', to='jobs.category'),
        ),
        # 2. add the new many-to-many list
        migrations.AddField(
            model_name='job',
            name='categories',
            field=models.ManyToManyField(blank=True, related_name='jobs', to='jobs.category'),
        ),
        # 3. copy the old single category into the list
        migrations.RunPython(copy_old_category, migrations.RunPython.noop),
        # 4. remove the old single field
        migrations.RemoveField(model_name='job', name='category'),
        # 5. company name may be left empty (default stays "Self")
        migrations.AlterField(
            model_name='job',
            name='c_name',
            field=models.CharField(blank=True, default='Self', max_length=200),
        ),
    ]
    