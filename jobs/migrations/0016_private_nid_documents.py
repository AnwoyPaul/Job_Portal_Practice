import shutil

from django.conf import settings
from django.db import migrations, models

import jobs.models


def move(source, target):
    """Move every file in source/nid_documents to target/nid_documents. Never overwrites."""
    folder = source / 'nid_documents'
    if not folder.is_dir():
        return
    for path in sorted(folder.rglob('*')):
        if not path.is_file():
            continue
        destination = target / path.relative_to(source)
        if destination.exists():
            print(f'\n  NOT moved, a file is already there: {path}')
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, destination)


def make_private(apps, schema_editor):
    # an empty database (for example the test database) must not touch your real files
    if not apps.get_model('jobs', 'Userinfo').objects.exists():
        return
    # the whole folder: old, replaced uploads are still public too
    move(settings.MEDIA_ROOT, settings.BASE_DIR / 'private_uploads')


def make_public(apps, schema_editor):
    if not apps.get_model('jobs', 'Userinfo').objects.exists():
        return
    move(settings.BASE_DIR / 'private_uploads', settings.MEDIA_ROOT)


class Migration(migrations.Migration):

    dependencies = [('jobs', '0015_skill_documents')]

    operations = [
        migrations.AlterField(
            model_name='userinfo',
            name='nid_document',
            field=models.FileField(storage=jobs.models.private_storage, upload_to='nid_documents/'),
        ),
        migrations.RunPython(make_private, make_public),
    ]
    