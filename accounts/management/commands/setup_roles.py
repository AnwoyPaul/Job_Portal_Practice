from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

# group name -> list of "app.model" -> allowed actions (add / change / delete / view)
ROLES = {
    'Staff': {
        'accounts.customuser': ['view', 'change'],
        'accounts.profile': ['view'],
        'jobs.category': ['view'],
        'jobs.job': ['view', 'change', 'delete'],
        'jobs.application': ['view'],
        'jobs.payment': ['view'],                 # Staff may look at payments, nobody can edit them
        'jobs.deliveryaddress': ['view'],
        'jobs.userinfo': ['view'],
        'jobs.skilldocument': ['view'],
        'chat.chatmessage': ['view', 'add'],      # read and answer the support chats
    },
    'Skill Reviewer': {
        'accounts.customuser': ['view'],
        'accounts.profile': ['view'],
        'jobs.job': ['view'],
        'jobs.userinfo': ['view'],
        'jobs.skilldocument': ['view', 'review'], # review = approve / reject (Meta.permissions)
    },
}


class Command(BaseCommand):
    help = 'Create (or refresh) the Staff and Skill Reviewer groups. Safe to run again.'

    def handle(self, *args, **options):
        # make sure every model has its 4 permissions in the database
        for app_config in apps.get_app_configs():
            create_permissions(app_config, verbosity=0)

        for group_name, models_map in ROLES.items():
            group, _ = Group.objects.get_or_create(name=group_name)
            permissions = []
            for app_model, actions in models_map.items():
                app_label, model_name = app_model.split('.')
                for action in actions:
                    permissions.append(Permission.objects.get(
                        content_type__app_label=app_label,
                        codename=f'{action}_{model_name}',
                    ))
            group.permissions.set(permissions)      # replaces the old list
            self.stdout.write(f'{group_name}: {len(permissions)} permissions')


            