from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db import transaction
from django.db.models import BooleanField, Case, Count, F, IntegerField, OuterRef, Q, Subquery, Sum, When
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import (
    CreateView, DeleteView, DetailView, FormView, ListView, TemplateView, UpdateView,
)

from accounts.models import Profile
from chat.models import ChatMessage
from chat.views import run_chat
from core.models import AuditLog, Notification
from jobs.models import Application, Category, DeliveryAddress, Job, Payment, SkillDocument, SkillReview, Userinfo

from .forms import CategoryForm, ServiceForm, UserCreateForm, UserEditForm

User = get_user_model()


def log(request, action, entity, entity_id, details=''):
    """Write one line in the audit log: who did what to which record."""
    AuditLog.objects.create(
        actor=request.user, action=action, entity=entity,
        entity_id=entity_id, details=details,
    )


def waiting_first(queryset, field):
    """A review queue: waiting rows on top, the OLDEST first. Then the decided rows, newest first."""
    waiting = When(**{field: 'pending'}, then=F('id'))       # decided rows get NULL
    return queryset.annotate(queue=Case(waiting, output_field=IntegerField())).order_by(
        F('queue').asc(nulls_last=True), '-id')


def may_manage(actor, target):
    """Who may suspend, edit or delete this account?
    The main admin: everybody. Staff: only customers and workers, never a colleague or an admin."""
    return actor.is_superuser or not (target.is_staff or target.is_superuser)


def search(queryset, text, *fields):
    """Keep rows where ANY of the fields contains the text. search(qs, 'ali', 'title', 'location')."""
    if text:
        condition = Q()
        for field in fields:
            condition |= Q(**{field + '__icontains': text})
        queryset = queryset.filter(condition)
    return queryset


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
            cards.append({'label': 'Services', 'value': Job.objects.count(), 'url': reverse('panel:service_list'),
                          'color': 'warning', 'icon': 'briefcase-fill'})
        if user.has_perm('jobs.view_skilldocument'):
            cards.append({'label': 'Skill documents to review', 'value': SkillDocument.objects.filter(status='pending').count(),
                          'url': reverse('panel:skill_list') + '?status=pending', 'color': 'secondary',
                          'icon': 'award'})
        if user.has_perm('jobs.review_skilldocument'):
            cards.append({'label': 'Services to review', 'value': Job.objects.filter(review_status='pending').count(),
                          'url': reverse('panel:service_list') + '?review=pending', 'color': 'warning',
                          'icon': 'briefcase'})
        if user.has_perm('jobs.view_application'):
            cards.append({'label': 'Bookings', 'value': Application.objects.filter(status='booked').count(),
                          'url': reverse('panel:booking_list') + '?status=booked', 'color': 'danger', 'icon': 'calendar-check-fill'})
        if user.has_perm('chat.view_chatmessage'):
            cards.append({'label': 'Support chats waiting', 'value': support_people().filter(waiting=True).count(),
                          'url': reverse('panel:support_list'), 'color': 'primary', 'icon': 'chat-dots'})
        context['recent_payments'] = []
        if user.has_perm('jobs.view_payment'):
            money = payment_totals()
            cards.append({'label': 'Money received', 'value': f"৳{money['total']:,.0f}",
                          'url': reverse('panel:payment_list') + '?status=paid', 'color': 'success', 'icon': 'cash-stack'})
            context['recent_payments'] = Payment.objects.select_related('application__job', 'application__applicant')[:6]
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
        context['can_manage'] = may_manage(self.request.user, person)      # hides buttons that would be refused
        context['documents'] = Userinfo.objects.filter(users=person).first()
        context['skills'] = SkillDocument.objects.filter(worker=person).select_related('category')
        context['jobs_posted'] = Job.objects.filter(posted_by=person).count()
        context['bookings'] = Application.objects.filter(applicant=person, status='booked').count()
        return context


class UserStatusView(PanelMixin, View):
    """Suspend or activate one user. POST only (there is no get method)."""
    permission_required = 'accounts.change_customuser'

    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        action = request.POST.get('action')

        if target.pk == request.user.pk or target.is_superuser or not may_manage(request.user, target):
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


# ------------------------------------------------- users: create / edit / password / delete
class ManageableUsersMixin:
    """Sub-admins reach only customers, workers and their OWN account (the rule of may_manage),
    even when they type another id in the address bar."""

    def get_queryset(self):
        users = User.objects.all()
        if not self.request.user.is_superuser:
            users = users.filter(is_superuser=False).filter(Q(is_staff=False) | Q(pk=self.request.user.pk))
        return users


class UserCreateView(PanelMixin, CreateView):
    permission_required = 'accounts.add_customuser'
    model = User
    form_class = UserCreateForm
    template_name = 'panel/user_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['acting_user'] = self.request.user         # the form needs to know who is acting
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'New user'
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        log(self.request, 'user.created', 'User', self.object.pk, f'role={self.object.role}')
        messages.success(self.request, f'{self.object.username} was created.')
        return response

    def get_success_url(self):
        return reverse('panel:user_detail', args=[self.object.pk])


class UserUpdateView(PanelMixin, ManageableUsersMixin, UpdateView):
    permission_required = 'accounts.change_customuser'
    form_class = UserEditForm
    template_name = 'panel/user_form.html'
    context_object_name = 'person'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['acting_user'] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = f'Edit {self.object.username}'
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        log(self.request, 'user.updated', 'User', self.object.pk, ', '.join(form.changed_data))
        messages.success(self.request, f'{self.object.username} was updated.')
        return response

    def get_success_url(self):
        return reverse('panel:user_detail', args=[self.object.pk])


class UserPasswordView(PanelMixin, ManageableUsersMixin, FormView):
    """Main admin sets a new password for a user (same rule as the Django admin)."""
    permission_required = 'accounts.change_customuser'
    form_class = SetPasswordForm
    template_name = 'panel/user_password.html'

    def has_permission(self):
        return self.request.user.is_superuser

    def get_target(self):
        # looked up only after the permission check has passed
        if not hasattr(self, 'target'):
            self.target = get_object_or_404(self.get_queryset(), pk=self.kwargs['pk'])
        return self.target

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.get_target()                 # SetPasswordForm wants the user as 1st argument
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['person'] = self.get_target()
        return context

    def form_valid(self, form):
        form.save()
        target = self.get_target()
        log(self.request, 'user.password_set', 'User', target.pk)
        messages.success(self.request, f'Password changed for {target.username}.')
        return redirect('panel:user_detail', pk=target.pk)


class UserDeleteView(PanelMixin, ManageableUsersMixin, DeleteView):
    """GET shows a confirm page, POST deletes."""
    permission_required = 'accounts.delete_customuser'
    template_name = 'panel/user_confirm_delete.html'
    context_object_name = 'person'
    success_url = reverse_lazy('panel:user_list')

    def form_valid(self, form):
        target = self.object
        if target.pk == self.request.user.pk or target.is_superuser:
            messages.error(self.request, 'You cannot delete this account.')
            return redirect('panel:user_detail', pk=target.pk)
        log(self.request, 'user.deleted', 'User', target.pk, target.username)
        messages.warning(self.request, f'{target.username} was deleted.')
        return super().form_valid(form)


# =====================================================================================
# More modules. Same recipe each time: URL -> view (PanelMixin + permission) -> template.
# =====================================================================================
class PanelListView(PanelMixin, ListView):
    """Base for every list page: paging + the search text + a querystring that keeps filters on page 2."""
    paginate_by = 10

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop('page', None)
        context['q'] = self.request.GET.get('q', '')
        context['querystring'] = params.urlencode()
        return context


class PanelFormMixin:
    """Shared by create/edit pages: title, cancel link, audit log, success message, redirect to the list."""
    page_title = ''
    list_name = ''        # url name of the list page, e.g. 'panel:category_list'
    audit_name = ''       # e.g. 'category'  ->  'category.created'
    template_name = 'panel/form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = self.page_title
        context['cancel_url'] = reverse(self.list_name)
        return context

    def form_valid(self, form):
        verb = 'created' if isinstance(self, CreateView) else 'updated'
        response = super().form_valid(form)
        log(self.request, f'{self.audit_name}.{verb}', self.audit_name.title(), self.object.pk, str(self.object))
        messages.success(self.request, f'{self.object} was {verb}.')
        return response

    def get_success_url(self):
        return reverse(self.list_name)


class PanelDeleteView(PanelMixin, DeleteView):
    """GET = confirm page, POST = delete. A child only sets model, permission, names."""
    template_name = 'panel/confirm_delete.html'
    list_name = ''
    audit_name = ''
    warning = 'This cannot be undone.'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cancel_url'] = reverse(self.list_name)
        context['label'] = str(self.object)
        context['warning'] = self.warning
        context['title'] = f'Delete {self.audit_name}'
        return context

    def form_valid(self, form):
        log(self.request, f'{self.audit_name}.deleted', self.audit_name.title(), self.object.pk, str(self.object))
        messages.warning(self.request, f'{self.object} was deleted.')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(self.list_name)


# ----------------------------------------------------------------- services (jobs.Job)
class ServiceListView(PanelListView):
    permission_required = 'jobs.view_job'
    template_name = 'panel/service_list.html'
    context_object_name = 'services'

    def get_queryset(self):
        services = Job.objects.select_related('posted_by').prefetch_related('categories')
        services = search(services, self.request.GET.get('q', '').strip(),
                          'title', 'location', 'posted_by__username')
        slug = self.request.GET.get('category', '')
        if slug:
            services = services.filter(categories__slug=slug)
        review = self.request.GET.get('review', '')
        if review in dict(Job.REVIEW_CHOICES):
            services = services.filter(review_status=review)
        return waiting_first(services, 'review_status')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = Category.objects.all()
        context['category'] = self.request.GET.get('category', '')
        return context


class ServiceDetailView(PanelMixin, DetailView):
    permission_required = 'jobs.view_job'
    model = Job
    template_name = 'panel/service_detail.html'
    context_object_name = 'service'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['bookings'] = Application.objects.filter(job=self.object).select_related('applicant')
        context['proofs'] = SkillDocument.objects.filter(
            worker=self.object.posted_by, status='approved',
            category__in=self.object.categories.all()).select_related('category')
        return context


class ServiceReviewView(PanelMixin, View):
    """Does the service match its categories? Approve or reject. POST only."""
    permission_required = 'jobs.review_skilldocument'

    def post(self, request, pk):
        job = get_object_or_404(Job.objects.select_related('posted_by'), pk=pk)
        action = request.POST.get('action')
        reason = request.POST.get('reason', '').strip()[:300]
        back = redirect('panel:service_detail', pk=job.pk)

        if job.posted_by_id == request.user.pk:
            messages.error(request, 'You cannot review your own service.')
            return back
        if action == 'approve':
            job.review_status, job.review_reason = 'approved', ''
            note = f'Your service "{job.title}" is approved.'
        elif action == 'reject' and reason:
            job.review_status, job.review_reason = 'rejected', reason
            note = f'Your service "{job.title}" was rejected. Reason: {reason}'
        else:
            messages.error(request, 'Write a reason to reject.')
            return back

        job.save(update_fields=['review_status', 'review_reason'])
        Notification.send(job.posted_by, 'verification', note, reverse('myjobs'))
        log(request, f'service.{job.review_status}', 'Service', job.pk, reason)
        messages.success(request, f'{job.title}: {job.review_status}.')
        return back


class ServiceUpdateView(PanelFormMixin, PanelMixin, UpdateView):
    permission_required = 'jobs.change_job'
    model = Job
    form_class = ServiceForm
    page_title = 'Edit service'
    list_name = 'panel:service_list'
    audit_name = 'service'


class ServiceDeleteView(PanelDeleteView):
    permission_required = 'jobs.delete_job'
    model = Job
    list_name = 'panel:service_list'
    audit_name = 'service'
    warning = 'Only a service without booking history can be deleted.'

    def form_valid(self, form):
        if self.object.has_history:
            messages.error(self.request, 'This service has bookings or payments, so it cannot be deleted. '
                                         'A reviewer can reject it to hide it from customers.')
            return redirect('panel:service_detail', pk=self.object.pk)
        return super().form_valid(form)


# ------------------------------------------------------------------ categories
class CategoryListView(PanelListView):
    permission_required = 'jobs.view_category'
    template_name = 'panel/category_list.html'
    context_object_name = 'categories'

    def get_queryset(self):
        categories = Category.objects.annotate(job_count=Count('jobs')).order_by('name')   # extra column: how many services
        return search(categories, self.request.GET.get('q', '').strip(), 'name', 'slug')


class CategoryCreateView(PanelFormMixin, PanelMixin, CreateView):
    permission_required = 'jobs.add_category'
    model = Category
    form_class = CategoryForm
    page_title = 'New category'
    list_name = 'panel:category_list'
    audit_name = 'category'


class CategoryUpdateView(PanelFormMixin, PanelMixin, UpdateView):
    permission_required = 'jobs.change_category'
    model = Category
    form_class = CategoryForm
    page_title = 'Edit category'
    list_name = 'panel:category_list'
    audit_name = 'category'


class CategoryDeleteView(PanelDeleteView):
    permission_required = 'jobs.delete_category'
    model = Category
    list_name = 'panel:category_list'
    audit_name = 'category'
    warning = 'Services keep existing, they only lose this category. To hide it instead, untick Active.'


# -------------------------------------------------------------- bookings (jobs.Application)
class BookingListView(PanelListView):
    permission_required = 'jobs.view_application'
    template_name = 'panel/booking_list.html'
    context_object_name = 'bookings'

    def get_queryset(self):
        bookings = (Application.objects.select_related('job', 'applicant')
                    .prefetch_related('payments').order_by('-id'))
        bookings = search(bookings, self.request.GET.get('q', '').strip(),
                          'job__title', 'applicant__username')
        status = self.request.GET.get('status', '')
        if status in dict(Application.STATUS_CHOICES):
            bookings = bookings.filter(status=status)
        return bookings

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['status'] = self.request.GET.get('status', '')
        context['statuses'] = Application.STATUS_CHOICES
        return context


# ------------------------------------------------------------------ payments (read only)
def payment_totals():
    """How much was really paid, online and in cash. Used by the dashboard and the payments page."""
    paid = Q(status='paid')
    sums = Payment.objects.aggregate(
        online=Sum('amount', filter=paid & Q(method='online')),
        cash=Sum('amount', filter=paid & Q(method='cash')),
        waiting=Sum('amount', filter=Q(status='pending', method='cash')),
    )
    sums = {name: value or 0 for name, value in sums.items()}      # Sum gives None when there are no rows
    sums['total'] = sums['online'] + sums['cash']
    return sums


class PaymentListView(PanelListView):
    """Every payment, online and cash. There is no edit or delete: a payment is a record of money."""
    permission_required = 'jobs.view_payment'
    template_name = 'panel/payment_list.html'
    context_object_name = 'payments'

    def get_queryset(self):
        payments = Payment.objects.select_related('application__job__posted_by', 'application__applicant')
        payments = search(payments, self.request.GET.get('q', '').strip(), 'tran_id', 'application__job__title',
                          'application__applicant__username', 'application__job__posted_by__username')
        status = self.request.GET.get('status', '')
        if status in dict(Payment.STATUS_CHOICES):
            payments = payments.filter(status=status)
        method = self.request.GET.get('method', '')
        if method in dict(Payment.METHOD_CHOICES):
            payments = payments.filter(method=method)
        return payments

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'status': self.request.GET.get('status', ''),
            'method': self.request.GET.get('method', ''),
            'statuses': Payment.STATUS_CHOICES,
            'methods': Payment.METHOD_CHOICES,
            'totals': payment_totals(),
        })
        return context


class BookingStatusView(PanelMixin, View):
    """POST only: change the status of one booking."""
    permission_required = 'jobs.change_application'

    def post(self, request, pk):
        booking = get_object_or_404(Application, pk=pk)
        status = request.POST.get('status')
        # the admin follows the same rule as the worker: no two confirmed jobs at the same time
        if status == 'booked' and Application.clashes(
                booking.job.posted_by, booking.scheduled_for, skip=booking.pk).exists():
            messages.error(request, 'This worker already has a confirmed job near that time.')
            return redirect('panel:booking_list')
        # a customer can have only one active booking of the same service (the database refuses a second one)
        if status in Application.ACTIVE and Application.objects.filter(
                job=booking.job_id, applicant=booking.applicant_id,
                status__in=Application.ACTIVE).exclude(pk=booking.pk).exists():
            messages.error(request, 'This customer already has a newer active booking of this service.')
            return redirect('panel:booking_list')
        if status in dict(Application.STATUS_CHOICES):
            changed = booking.status != status          # pressing the same status again tells nobody
            booking.status = status
            booking.save(update_fields=['status'])
            booking.job.sync_status()
            log(request, 'booking.status', 'Application', booking.pk, status)
            if changed:
                Notification.send(
                    booking.applicant, 'booking',
                    f'Your booking for {booking.job.title} is now: {booking.get_status_display()}.',
                    reverse('my-applications'),
                )
            messages.success(request, f'Booking #{booking.pk} is now {booking.get_status_display()}.')
        return redirect('panel:booking_list')


class BookingDeleteView(PanelDeleteView):
    permission_required = 'jobs.delete_application'
    model = Application
    list_name = 'panel:booking_list'
    audit_name = 'booking'


# ------------------------------------------------------ delivery addresses (read only)
class AddressListView(PanelListView):
    permission_required = 'jobs.view_deliveryaddress'
    template_name = 'panel/address_list.html'
    context_object_name = 'addresses'

    def get_queryset(self):
        addresses = DeliveryAddress.objects.select_related('user').order_by('-id')
        return search(addresses, self.request.GET.get('q', '').strip(),
                      'full_name', 'phone', 'city', 'area', 'user__username')


class AddressDetailView(PanelMixin, DetailView):
    permission_required = 'jobs.view_deliveryaddress'
    model = DeliveryAddress
    template_name = 'panel/address_detail.html'
    context_object_name = 'address'


# ------------------------------------------------- worker documents (jobs.Userinfo, read only)
class DocumentListView(PanelListView):
    permission_required = 'jobs.view_userinfo'
    template_name = 'panel/document_list.html'
    context_object_name = 'documents'

    def get_queryset(self):
        documents = Userinfo.objects.select_related('users', 'users__profile').order_by('-id')
        if not self.request.user.is_superuser:
            documents = documents.filter(users__is_superuser=False)
        return search(documents, self.request.GET.get('q', '').strip(),
                      'firstn', 'lastn', 'users__username')


class DocumentDetailView(PanelMixin, DetailView):
    permission_required = 'jobs.view_userinfo'
    template_name = 'panel/document_detail.html'
    context_object_name = 'document'

    def get_queryset(self):
        documents = Userinfo.objects.select_related('users', 'users__profile')
        if not self.request.user.is_superuser:
            documents = documents.filter(users__is_superuser=False)
        return documents


# ------------------------------------------------- skill documents (jobs.SkillDocument) + approve / reject
class SkillDocumentListView(PanelListView):
    permission_required = 'jobs.view_skilldocument'
    template_name = 'panel/skill_list.html'
    context_object_name = 'skills'

    def get_queryset(self):
        skills = SkillDocument.objects.select_related('worker', 'worker__profile', 'category')
        if not self.request.user.is_superuser:
            skills = skills.filter(worker__is_superuser=False)
        status = self.request.GET.get('status', '')
        if status in dict(SkillDocument.STATUS_CHOICES):       # ignore a status typed by hand
            skills = skills.filter(status=status)
        return search(waiting_first(skills, 'status'), self.request.GET.get('q', '').strip(),
                      'title', 'worker__username', 'category__name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['status'] = self.request.GET.get('status', '')
        context['statuses'] = SkillDocument.STATUS_CHOICES
        return context


class SkillDocumentDetailView(PanelMixin, DetailView):
    permission_required = 'jobs.view_skilldocument'
    template_name = 'panel/skill_detail.html'
    context_object_name = 'skill'

    def get_queryset(self):
        skills = SkillDocument.objects.select_related('worker', 'worker__profile', 'category', 'reviewed_by')
        if not self.request.user.is_superuser:
            skills = skills.filter(worker__is_superuser=False)
        return skills

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # the worker's other documents, so the reviewer sees the whole picture
        context['others'] = (SkillDocument.objects.filter(worker=self.object.worker)
                             .exclude(pk=self.object.pk).select_related('category'))
        context['categories'] = Category.objects.filter(is_active=True)
        context['checks'] = SkillReview.CHECKS.items()
        context['history'] = self.object.reviews.select_related('reviewer')
        # the name to compare with the name on the file
        context['details'] = Userinfo.objects.filter(users=self.object.worker).first()
        return context


class SkillDocumentReviewView(PanelMixin, View):
    """Approve, reject or ask more about ONE skill document. POST only.
    Needs the permission jobs.review_skilldocument (the Skill Reviewer group has it)."""
    permission_required = 'jobs.review_skilldocument'

    def post(self, request, pk):
        skills = SkillDocument.objects.select_related('worker')
        if not request.user.is_superuser:
            skills = skills.filter(worker__is_superuser=False)           # a guessed id gives 404
        skill = get_object_or_404(skills, pk=pk)
        action = request.POST.get('action')
        reason = request.POST.get('reason', '').strip()[:300]
        back = redirect('panel:skill_detail', pk=skill.pk)

        if skill.worker_id == request.user.pk:
            messages.error(request, 'You cannot review your own documents.')
            return back

        # the ticked boxes of the checklist, like {'file_readable': True, 'name_matches': False, ...}
        checks = {name: name in request.POST for name in SkillReview.CHECKS}

        if action == 'approve':
            if not all(checks.values()):
                messages.error(request, 'Tick every point of the checklist before you approve.')
                return back
            # the approval is for one kind of work: older documents may not have it yet
            if skill.category is None:
                chosen = request.POST.get('category', '')
                if chosen.isdigit():
                    skill.category = Category.objects.filter(pk=chosen, is_active=True).first()
            if skill.category is None:
                messages.error(request, 'Choose the kind of work this document proves.')
                return back
            skill.status = 'approved'
            skill.reject_reason = ''
            note = (f'Your skill document "{skill.title}" is approved. '
                    f'You can now post services in {skill.category.name}.')
        elif action == 'reject':
            if not reason:
                messages.error(request, 'Write a reason, so the worker knows what to fix.')
                return back
            skill.status = 'rejected'
            skill.reject_reason = reason
            note = f'Your skill document "{skill.title}" was rejected. Reason: {reason}'
        elif action == 'more_info':
            if not reason:
                messages.error(request, 'Write what is missing, so the worker knows what to add.')
                return back
            skill.status = 'more_info'
            skill.reject_reason = reason          # the same box: the message for the worker
            note = f'We need more information about "{skill.title}": {reason}'
        else:
            return back

        skill.reviewed_by = request.user
        skill.reviewed_at = timezone.now()
        with transaction.atomic():                # the document and its history row: both or none
            skill.save(update_fields=['category', 'status', 'reject_reason', 'reviewed_by', 'reviewed_at'])
            SkillReview.objects.create(document=skill, reviewer=request.user, decision=skill.status,
                                       note=reason, **checks)

        Notification.send(skill.worker, 'verification', note, reverse('skill-list'))
        log(request, f'skill.{skill.status}', 'SkillDocument', skill.pk, reason)
        messages.success(request, f'{skill.worker.username}: "{skill.title}" - {skill.get_status_display().lower()}.')
        return back


# ---------------------------------------------------- customer profiles (accounts.Profile)
class ProfileListView(PanelListView):
    permission_required = 'accounts.view_profile'
    template_name = 'panel/profile_list.html'
    context_object_name = 'profiles'

    def get_queryset(self):
        profiles = Profile.objects.select_related('user').order_by('-id')
        if not self.request.user.is_superuser:
            profiles = profiles.filter(user__is_superuser=False)
        return search(profiles, self.request.GET.get('q', '').strip(),
                      'user__username', 'phone', 'area_text')


# ------------------------------------------------------------------ notifications
class NotificationListView(PanelListView):
    permission_required = 'core.view_notification'
    template_name = 'panel/notification_list.html'
    context_object_name = 'notifications'

    def get_queryset(self):
        items = Notification.objects.select_related('user').order_by('-id')
        items = search(items, self.request.GET.get('q', '').strip(), 'message', 'user__username')
        kind = self.request.GET.get('type', '')
        if kind in dict(Notification.type_Choices):
            items = items.filter(type=kind)
        state = self.request.GET.get('state', '')
        if state == 'unread':
            items = items.filter(read_at__isnull=True)
        elif state == 'read':
            items = items.filter(read_at__isnull=False)
        return items

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['type'] = self.request.GET.get('type', '')
        context['state'] = self.request.GET.get('state', '')
        context['types'] = Notification.type_Choices
        return context


class NotificationDeleteView(PanelDeleteView):
    permission_required = 'core.delete_notification'
    model = Notification
    list_name = 'panel:notification_list'
    audit_name = 'notification'


# ------------------------------------------------------------------ activity log
class ActivityLogView(PanelListView):
    permission_required = 'core.view_auditlog'
    template_name = 'panel/activity_list.html'
    context_object_name = 'entries'
    paginate_by = 20

    def get_queryset(self):
        entries = AuditLog.objects.select_related('actor').order_by('-id')
        entries = search(entries, self.request.GET.get('q', '').strip(),
                         'action', 'details', 'actor__username')
        entity = self.request.GET.get('entity', '')
        if entity:
            entries = entries.filter(entity=entity)
        return entries

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['entity'] = self.request.GET.get('entity', '')
        context['entities'] = AuditLog.objects.order_by().values_list('entity', flat=True).distinct()
        return context


# ---------------------------------------------------- support chats (chat app)
def support_people():
    """Users who have a support chat, each with its last message.
    waiting = the user wrote last, so nobody has answered yet."""
    last = ChatMessage.objects.filter(member=OuterRef('pk')).order_by('-id')
    return User.objects.filter(support_messages__isnull=False).distinct().annotate(
        last_id=Subquery(last.values('id')[:1]),
        last_text=Subquery(last.values('text')[:1]),
        last_time=Subquery(last.values('created_at')[:1]),
        last_sender=Subquery(last.values('sender')[:1]),
        waiting=Case(When(last_sender=F('pk'), then=True), default=False, output_field=BooleanField()),
    )


class SupportListView(PanelListView):
    """The inbox: chats that wait for an answer come first."""
    permission_required = 'chat.view_chatmessage'
    template_name = 'panel/support_list.html'
    context_object_name = 'people'

    def get_queryset(self):
        people = support_people().select_related('profile').order_by('-waiting', '-last_id')
        return search(people, self.request.GET.get('q', '').strip(), 'username', 'first_name', 'last_name')


class SupportChatView(PanelMixin, View):
    """The staff side of one support chat. The work is done by run_chat() in chat/views.py."""
    permission_required = ('chat.view_chatmessage', 'chat.add_chatmessage')

    def get(self, request, pk):
        person = get_object_or_404(User, pk=pk, is_staff=False, is_superuser=False)
        tell = [(person, 'Our staff answered you in the support chat.', reverse('support-chat'))]
        return run_chat(request, {'member': person}, True, tell, 'panel/support_chat.html', {'person': person})

    post = get          # run_chat() looks at request.method itself
