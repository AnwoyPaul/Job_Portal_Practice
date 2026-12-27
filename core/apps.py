from django.apps import AppConfig
from django.contrib.admin import apps as admin_apps


class CoreConfig(AppConfig):
    name = 'core'


# Tells Django to use OUR admin site (core/admin_site.py) instead of the default one.
# default = False: this class is used only because settings.py names it on purpose.
class ODDJobBDAdminConfig(admin_apps.AdminConfig):
    default = False
    default_site = 'core.admin_site.ODDJobBDAdminSite'
    