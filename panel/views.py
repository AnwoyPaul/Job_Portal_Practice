from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db.models import Q
from django.shortcuts import redirect
from django.views.generic import ListView

User = get_user_model()


class PanelMixin(LoginRequiredMixin, PermissionRequiredMixin):
    def has_permission(self):
        return self.request.user.is_staff and super().has_permission()

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        messages.error(self.request, 'You do not have permission to open that page.')
        return redirect('home')


class UserListView(PanelMixin, ListView):
    permission_required = 'accounts.view_customuser'
    template_name = 'panel/user_list.html'
    context_object_name = 'users'
    paginate_by = 9

    def get_queryset(self):
        users = User.objects.select_related('profile').order_by('-date_joined')
        if not self.request.user.is_superuser:
            users = users.filter(is_superuser=False)

        q = self.request.GET.get('q', '').strip()
        if q:
            users = users.filter(
                Q(username__icontains=q) | Q(email__icontains=q) |
                Q(first_name__icontains=q) | Q(last_name__icontains=q)
            )
        role = self.request.GET.get('role', '')
        if role in dict(User.ROLE_CHOICES):
            users = users.filter(role=role)
        status = self.request.GET.get('status', '')
        if status == 'active':
            users = users.filter(is_active=True)
        elif status == 'suspended':
            users = users.filter(is_active=False)
        return users

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop('page', None)
        context.update({
            'q': self.request.GET.get('q', ''),
            'role': self.request.GET.get('role', ''),
            'status': self.request.GET.get('status', ''),
            'roles': User.ROLE_CHOICES,
            'querystring': params.urlencode(),
        })
        return context