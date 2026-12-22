from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from core.models import AuditLog
from jobs.models import Application, Job, Userinfo

User = get_user_model()


def log(request, action, entity, entity_id, details=''):
    """Write one line in the audit log: who did what to which record."""
    AuditLog.objects.create(
        actor=request.user, action=action, entity=entity,
        entity_id=entity_id, details=details,
    )


class PanelMixin(LoginRequiredMixin, PermissionRequiredMixin):
    """Every panel page: logged in + is_staff + the permission in permission_required.
    The main admin passes (superuser). A sub-admin passes only if their group has it."""

    def has_permission(self):
        return self.request.user.is_staff and super().has_permission()

    def handle_no_permission(self):
        user = self.request.user
        if not user.is_authenticated:
            return super().handle_no_permission()          # not logged in -> login page
        messages.error(self.request, 'You do not have permission to open that page.')
        return redirect('panel:dashboard' if user.is_staff else 'home')


# ---------------------------------------------------------------- dashboard
class DashboardView(PanelMixin, TemplateView):
    template_name = 'panel/dashboard.html'
    permission_required = ()          # empty = every staff member may open the dashboard

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        users_url = reverse('panel:user_list')
        cards = []

        # a card is added only if the person may see that data
        if user.has_perm('accounts.view_customuser'):
            cards += [
                {'label': 'Total users', 'value': User.objects.count(), 'url': users_url,
                 'color': 'primary', 'icon': 'people-fill'},
                {'label': 'Workers', 'value': User.objects.filter(role='worker').count(),
                 'url': users_url + '?role=worker', 'color': 'success', 'icon': 'tools'},
                {'label': 'Customers', 'value': User.objects.filter(role='customer').count(),
                 'url': users_url + '?role=customer', 'color': 'info', 'icon': 'person-fill'},
            ]
        if user.has_perm('jobs.view_job'):
            cards.append({'label': 'Services', 'value': Job.objects.count(), 'url': '',
                          'color': 'warning', 'icon': 'briefcase-fill'})
        if user.has_perm('jobs.view_application'):
            cards.append({'label': 'Bookings', 'value': Application.objects.filter(status='booked').count(),
                          'url': '', 'color': 'danger', 'icon': 'calendar-check-fill'})
        context['cards'] = cards

        context['newest_users'] = []
        if user.has_perm('accounts.view_customuser'):
            people = User.objects.select_related('profile').order_by('-date_joined')
            if not user.is_superuser:
                people = people.filter(is_superuser=False)
            context['newest_users'] = people[:5]

        context['activity'] = []
        if user.has_perm('core.view_auditlog'):
            context['activity'] = AuditLog.objects.select_related('actor').order_by('-id')[:8]
        return context


# -------------------------------------------------------------------- users
class UserListView(PanelMixin, ListView):
    permission_required = 'accounts.view_customuser'
    template_name = 'panel/user_list.html'
    context_object_name = 'users'
    paginate_by = 9

    def get_queryset(self):
        users = User.objects.select_related('profile').order_by('-date_joined')
        if not self.request.user.is_superuser:
            users = users.filter(is_superuser=False)       # sub-admins never see the main admin

        q = self.request.GET.get('q', '').strip()
        if q:
            users = users.filter(
                Q(username__icontains=q) | Q(email__icontains=q) |
                Q(first_name__icontains=q) | Q(last_name__icontains=q)
            )
        role = self.request.GET.get('role', '')
        if role in dict(User.ROLE_CHOICES):                # ignore a role typed by hand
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
            'querystring': params.urlencode(),             # page 2 keeps the search
        })
        return context


class UserDetailView(PanelMixin, DetailView):
    permission_required = 'accounts.view_customuser'
    template_name = 'panel/user_detail.html'
    context_object_name = 'person'

    def get_queryset(self):
        users = User.objects.select_related('profile')
        if not self.request.user.is_superuser:
            users = users.filter(is_superuser=False)       # a guessed id of the main admin gives 404
        return users

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        person = self.object
        context['documents'] = Userinfo.objects.filter(users=person).first()
        context['jobs_posted'] = Job.objects.filter(posted_by=person).count()
        context['bookings'] = Application.objects.filter(applicant=person, status='booked').count()
        return context


class UserStatusView(PanelMixin, View):
    """Suspend or activate one user. POST only (there is no get method)."""
    permission_required = 'accounts.change_customuser'

    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        action = request.POST.get('action')

        if target.pk == request.user.pk or target.is_superuser:
            messages.error(request, 'You cannot change this account.')
        elif action == 'suspend':
            target.is_active = False
            target.suspension_reason = request.POST.get('reason', '').strip()[:300]
            target.save(update_fields=['is_active', 'suspension_reason'])
            log(request, 'user.suspended', 'User', target.pk, target.suspension_reason)
            messages.warning(request, f'{target.username} is suspended.')
        elif action == 'activate':
            target.is_active = True
            target.suspension_reason = ''
            target.save(update_fields=['is_active', 'suspension_reason'])
            log(request, 'user.activated', 'User', target.pk)
            messages.success(request, f'{target.username} is active again.')

        # return to the page the button was on, but only inside our own site
        back = request.POST.get('next', '')
        if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
            back = 'panel:user_list'
        return redirect(back)
    