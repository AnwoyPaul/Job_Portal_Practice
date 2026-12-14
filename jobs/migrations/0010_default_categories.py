from django.db import migrations

DEFAULTS = [
    ('Home Services', 'home'),
    ('Electrical', 'electrical'),
    ('Plumbing', 'plumbing'),
    ('Appliance Repair', 'appliance'),
    ('Beauty & Shifting', 'beauty'),
]


def add_defaults(apps, schema_editor):
    Category = apps.get_model('jobs', 'Category')
    for name, slug in DEFAULTS:
        Category.objects.get_or_create(slug=slug, defaults={'name': name})


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0009_category'),
    ]

    operations = [
        migrations.RunPython(add_defaults, migrations.RunPython.noop),
    ]
    