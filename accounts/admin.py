from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.utils.safestring import mark_safe

from .models import CustomUser, Profile


# Django's built-in user forms are made for the default User model.
# These two copies point to OUR CustomUser model.
class CustomUserCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = CustomUser
        fields = ('username', 'role')


class CustomUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = CustomUser


# role -> the Group that gives the permissions (see setup_roles command)
ROLE_GROUPS = {
    'staff': 'Staff',
    'reviewer': 'Skill Reviewer',
}


class CustomUserAdmin(UserAdmin):

    form = CustomUserChangeForm
    add_form = CustomUserCreationForm

    # ---------- the list page (Read) ----------
    list_display = ['username', 'full_name', 'email', 'role', 'status', 'date_joined']
    list_filter = ['role', 'is_active']
    search_fields = ['username', 'email', 'first_name', 'last_name']
    ordering = ['-date_joined']
    actions = ['activate_users', 'suspend_users']

    @admin.display(description='Name')
    def full_name(self, obj):
        return obj.get_full_name() or '-'

    @admin.display(description='Status', ordering='is_active')
    def status(self, obj):
        if obj.is_active:
            return mark_safe('<span style="color:#0b7a5f;font-weight:600">Active</span>')
        return mark_safe('<span style="color:#c0392b;font-weight:600">Suspended</span>')

    # ---------- the forms (Create / Update) ----------
    fieldsets = UserAdmin.fieldsets + (
        ('ODDJobBD', {'fields': ('role', 'suspension_reason')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'role', 'usable_password', 'password1', 'password2'),
        }),
    )

    # Staff / reviewer see a SMALL form: no password, no permissions, no role.
    def get_fieldsets(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            return (
                (None, {'fields': ('username', 'role')}),
                ('Personal info', {'fields': ('first_name', 'last_name', 'email')}),
                ('Status', {'fields': ('is_active', 'suspension_reason')}),
            )
        return super().get_fieldsets(request, obj)

    def get_readonly_fields(self, request, obj=None):
        if request.user.is_superuser:
            return []
        return ['username', 'role']

    # Only the real admin may set a password from the admin site.
    def user_change_password(self, request, id, form_url=''):
        if not request.user.is_superuser:
            raise PermissionDenied
        return super().user_change_password(request, id, form_url)

    # Staff must not even see the superusers in the list.
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(is_superuser=False)

    # Staff may change customers and workers, but not a colleague (their own page stays open).
    def has_change_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser and obj.is_staff and obj.pk != request.user.pk:
            return False
        return super().has_change_permission(request, obj)

    def without_colleagues(self, request, queryset):
        # the two bulk actions below follow the same rule
        return queryset if request.user.is_superuser else queryset.filter(is_staff=False)

    # ---------- the role rule ----------
    # role decides is_staff / is_superuser, so you set ONE thing (role).
    def save_model(self, request, obj, form, change):
        role_changed = not change or 'role' in form.changed_data
        if request.user.is_superuser and role_changed and obj.pk != request.user.pk:
            obj.is_superuser = obj.role == 'admin'
            obj.is_staff = obj.role in ('admin', 'staff', 'reviewer')
        super().save_model(request, obj, form, change)

    # Groups are saved AFTER the user, so we fix them here.
    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        obj = form.instance
        role_changed = not change or 'role' in form.changed_data
        if request.user.is_superuser and role_changed and obj.pk != request.user.pk:
            obj.groups.remove(*Group.objects.filter(name__in=ROLE_GROUPS.values()))
            if obj.role in ROLE_GROUPS:
                group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[obj.role])
                obj.groups.add(group)

    # ---------- bulk actions ----------
    @admin.action(description='Activate selected users', permissions=['change'])
    def activate_users(self, request, queryset):
        count = self.without_colleagues(request, queryset).update(is_active=True)
        self.message_user(request, f'{count} user(s) activated.')

    @admin.action(description='Suspend selected users', permissions=['change'])
    def suspend_users(self, request, queryset):
        # never suspend yourself or a superuser
        queryset = queryset.exclude(pk=request.user.pk).exclude(is_superuser=True)
        count = self.without_colleagues(request, queryset).update(is_active=False)
        self.message_user(request, f'{count} user(s) suspended.', messages.WARNING)


class ProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'phone', 'area_text']
    search_fields = ['user__username', 'phone', 'area_text']


admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(Profile, ProfileAdmin)