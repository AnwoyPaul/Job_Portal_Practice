from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group

from accounts.admin import ROLE_GROUPS
from django.utils.text import slugify
from jobs.forms import JobForm
from jobs.models import Category        # role -> group name, written once in accounts/admin.py

User = get_user_model()


def style_fields(form):
    """Give every field the Bootstrap/AdminLTE class, so the template can just print {{ field }}."""
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)):
            widget.attrs['class'] = 'form-check-input'
        elif isinstance(widget, forms.Select):
            widget.attrs['class'] = 'form-select'
        else:
            widget.attrs['class'] = 'form-control'


def apply_role(user):
    """The ONE role rule: role decides is_superuser and is_staff."""
    user.is_superuser = user.role == 'admin'
    user.is_staff = user.role in ('admin', 'staff', 'reviewer')


def apply_groups(user):
    """Role decides the permission group (Staff, Skill Reviewer). Others get none."""
    user.groups.remove(*Group.objects.filter(name__in=ROLE_GROUPS.values()))
    if user.role in ROLE_GROUPS:
        group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[user.role])
        user.groups.add(group)


class UserCreateForm(UserCreationForm):
    """New user. Password is typed twice. Only the main admin may choose staff roles."""

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'role')

    def __init__(self, *args, acting_user, **kwargs):
        super().__init__(*args, **kwargs)
        if not acting_user.is_superuser:
            # a sub-admin can create customers and workers only
            self.fields['role'].choices = [c for c in User.ROLE_CHOICES if c[0] in ('customer', 'worker')]
        style_fields(self)

    def save(self, commit=True):
        user = super().save(commit=False)
        apply_role(user)
        if commit:
            user.save()
            apply_groups(user)
        return user


class UserEditForm(forms.ModelForm):
    """Edit one user. The role is changed only by the main admin, and never on your own account."""

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'role', 'is_active', 'suspension_reason')
        widgets = {'suspension_reason': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, acting_user, **kwargs):
        super().__init__(*args, **kwargs)
        self.acting_user = acting_user
        if not acting_user.is_superuser:
            del self.fields['role']                       # sub-admins cannot change roles
        elif self.instance.pk == acting_user.pk:
            self.fields['role'].disabled = True           # you cannot change your own role
        if self.instance.pk == acting_user.pk:
            self.fields['is_active'].disabled = True      # and you cannot suspend yourself
        style_fields(self)

    def save(self, commit=True):
        user = super().save(commit=False)
        role_changed = 'role' in self.changed_data
        if role_changed:
            apply_role(user)
        if commit:
            user.save()
            if role_changed:
                apply_groups(user)
        return user


class ServiceForm(JobForm):
    """The website's own JobForm, restyled for the panel. Reusing it keeps the rules in one place."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['categories'].queryset = Category.objects.all()   # also inactive ones, so none is lost on save
        style_fields(self)


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ('name', 'slug', 'is_active')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slug'].required = False
        self.fields['slug'].help_text = 'Used in the web address. Leave empty to make it from the name.'
        style_fields(self)

    def clean(self):
        data = super().clean()
        if not data.get('slug') and data.get('name'):
            data['slug'] = slugify(data['name'])
        return data
    