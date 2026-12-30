from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from core.models import Notification
from django.contrib import messages
from django.views.generic import DetailView, ListView, UpdateView, CreateView, DeleteView
from .forms import DeliveryAddressForm, JobForm, PriceOptionFormSet, SkillDocumentForm, UserInfoForm
from .models import Application, Category, DeliveryAddress, Job, SkillDocument, Userinfo
from django.db.models import Prefetch, Q
from django import forms
from django.db import transaction
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView
from django.contrib.auth import get_user_model




# the approved skill documents of each poster, loaded once for all cards (used by user.is_verified)
APPROVED_SKILLS = Prefetch(
    'posted_by__skill_documents',
    queryset=SkillDocument.objects.filter(status='approved'),
    to_attr='approved_skills',
)

# a worker may keep at most this many skill documents
MAX_SKILL_DOCS = 10


def reviewers(worker_id):
    """Every admin and Skill Reviewer, except the worker himself."""
    codename = 'review_skilldocument'
    return (
        get_user_model().objects
        .filter(
            Q(is_superuser=True)
            | Q(is_staff=True, groups__permissions__codename=codename)
            | Q(is_staff=True, user_permissions__codename=codename),
            is_active=True,
        )
        .exclude(pk=worker_id)                # nobody reviews their own work
        .distinct()
    )


def notify_reviewers(skill, resent=False):
    """Tell every admin and Skill Reviewer that a document is waiting."""
    verb = 'sent again' if resent else 'added'
    for person in reviewers(skill.worker_id):
        Notification.send(
            person, 'verification',
            f'{skill.worker.username} {verb} a skill document for review: "{skill.title}".',
            reverse('panel:skill_detail', args=[skill.pk]),
        )


def send_for_review(request, job):
    for person in reviewers(job.posted_by_id):
        Notification.send(
            person, 'verification',
            f'{job.posted_by.username} sent a service for review: "{job.title}".',
            reverse('panel:service_detail', args=[job.pk]),
        )
    messages.success(request, 'Sent for review. Customers see it after a reviewer approves it.')


def can_see_worker(viewer, worker):
    """Who may open a worker's profile and approved documents."""
    if not viewer.is_authenticated or worker.role != 'worker':
        return False
    if viewer == worker or viewer.has_perm('jobs.view_skilldocument'):
        return True
    return worker.is_active and (
        Job.objects.visible().filter(posted_by=worker).exists()
        or Application.objects.filter(
            applicant=viewer, job__posted_by=worker, status__in=('pending', 'booked', 'completed')
        ).exists()
    )


def approved_documents(worker):
    return (
        SkillDocument.objects
        .filter(worker=worker, status='approved', category__isnull=False)
        .select_related('category')
    )


# ?sort=low / ?sort=high on the browse page (anything else = newest first)
SORT_CHOICES = {
    'low': 'salary',
    'high': '-salary',
}


class JobListView(ListView):

    model = Job
    template_name = 'jobs/job_list.html'
    context_object_name = 'all_jobs'

    def get_queryset(self):

        # only verified services of active workers are shown
        jobs = (
            Job.objects.visible()
            .select_related('posted_by')
            .prefetch_related('categories', APPROVED_SKILLS)
        )

        # Search
        q = self.request.GET.get('q', '').strip()

        if q:
            jobs = jobs.filter(
                Q(title__icontains=q) |
                Q(description__icontains=q) |
                Q(location__icontains=q) |
                Q(c_name__icontains=q) |
                Q(categories__name__icontains=q)      # "home" finds jobs in the Home category
            ).distinct()

        # Category filtering
        category = self.request.GET.get('category', '')

        if category:
            jobs = jobs.filter(
                categories__slug=category
            ).distinct()

        # Sort (price low to high, high to low). Default stays newest first.
        sort = self.request.GET.get('sort', '')

        if sort in SORT_CHOICES:
            jobs = jobs.order_by(SORT_CHOICES[sort], '-id')

        return jobs
    


# Show individual job details
class JobDetailsView(DetailView):

    model = Job
    template_name = 'jobs/job_details.html'
    context_object_name = 'job'

    def get_queryset(self):
        # a hidden service gives 404, also when the address is typed by hand.
        # Exceptions: its owner, and a customer who already booked it.
        allowed = Q(pk__in=Job.objects.visible().values('pk'))
        user = self.request.user
        if user.is_authenticated:
            booked = Application.objects.filter(applicant=user, status__in=('pending', 'booked', 'completed'))
            allowed |= Q(posted_by=user) | Q(pk__in=booked.values('job_id'), posted_by__is_active=True)
        return Job.objects.filter(allowed)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        # this user's cart row for this job, or None
        if user.is_authenticated:
            context['my_application'] = Application.objects.filter(
                job=self.object, applicant=user, status__in=Application.ACTIVE
            ).first()
        else:
            context['my_application'] = None

        # the sizes / packages the worker offers (empty list = one fixed price)
        context['price_options'] = self.object.options.all()

        context['is_listed'] = Job.objects.visible().filter(pk=self.object.pk).exists()

        # the worker: proof for THIS kind of work, and a few facts
        worker = self.object.posted_by
        context['verified_skills'] = approved_documents(worker).filter(
            category__in=self.object.categories.all()
        )
        context['worker_info'] = Userinfo.objects.filter(users=worker).first()
        context['can_see_worker'] = can_see_worker(user, worker)

        # other services that share a category with this one (shown on the left)
        context['similar_jobs'] = (
            Job.objects
            .visible()
            .filter(categories__in=self.object.categories.all())
            .exclude(pk=self.object.pk)
            .distinct()[:6]
        )
        return context

# Worker can create and update information
class MyProfileView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):

    model = Userinfo
    form_class = UserInfoForm

    template_name = 'jobs/profile_form.html'
    context_object_name = 'profile'

    success_url = reverse_lazy('profileV')

    def test_func(self):
        return self.request.user.role == 'worker'

    def get_object(self, queryset=None):

        profile = Userinfo.objects.filter(
            users=self.request.user
        ).first()

        if profile is None:
            return Userinfo(users=self.request.user)

        return profile

    def form_valid(self, form):

        form.instance.users = self.request.user

        return super().form_valid(form)


# Worker can see their information
class ProfileView(LoginRequiredMixin, UserPassesTestMixin, DetailView):

    model = Userinfo
    template_name = 'jobs/profile.html'
    context_object_name = 'profiledetails'

    def test_func(self):
        return self.request.user.role == 'worker'

    def get(self, request, *args, **kwargs):
        return redirect('profileV')              # one profile page now
 
    def get_object(self, queryset=None):

        profiledetails = Userinfo.objects.filter(
            users=self.request.user
        ).first()

        if profiledetails is None:
            return Userinfo(users=self.request.user)

        return profiledetails


# ------------------------------------------------------------------ skill documents
# A worker keeps SEVERAL proofs of skill (certificates, licences) on their own page.
# A Skill Reviewer approves or rejects each one in the admin panel.
class SkillWorkerMixin(LoginRequiredMixin, UserPassesTestMixin):

    def test_func(self):
        return self.request.user.role == 'worker'


# My skill documents, with the status of each one
class SkillListView(SkillWorkerMixin, ListView):

    template_name = 'jobs/skill_list.html'
    context_object_name = 'skills'

    def get_queryset(self):
        # only MY documents, grouped by kind of work
        return (SkillDocument.objects.filter(worker=self.request.user)
                .select_related('category').order_by('category__name', '-id'))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_verified'] = self.request.user.is_verified
        context['can_add'] = len(context['skills']) < MAX_SKILL_DOCS
        context['unused'] = Category.objects.filter(is_active=True).exclude(
            pk__in=[s.category_id for s in context['skills'] if s.category_id])
        return context


# Add one document. It starts as "pending".
class SkillCreateView(SkillWorkerMixin, CreateView):

    model = SkillDocument
    form_class = SkillDocumentForm
    template_name = 'jobs/skill_form.html'
    success_url = reverse_lazy('skill-list')

    def dispatch(self, request, *args, **kwargs):
        # stop a worker who already has the maximum (the page is not even shown)
        if (request.user.is_authenticated and request.user.role == 'worker'
                and SkillDocument.objects.filter(worker=request.user).count() >= MAX_SKILL_DOCS):
            messages.error(request, f'You can keep up to {MAX_SKILL_DOCS} skill documents. Delete one first.')
            return redirect('skill-list')
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        # "Add another" on one kind of work preselects it
        chosen = self.request.GET.get('category', '')
        return {'category': chosen} if chosen.isdigit() else {}

    def form_valid(self, form):
        form.instance.worker = self.request.user       # the status stays "pending" (the default)
        response = super().form_valid(form)
        notify_reviewers(self.object)
        messages.success(self.request, 'Document sent for review.')
        if 'add_another' in self.request.POST:
            return redirect(f"{reverse('skill-add')}?category={self.object.category_id}")
        return response


# Fix a pending or rejected document and send it again. An approved one cannot be edited.
class SkillUpdateView(SkillWorkerMixin, UpdateView):

    model = SkillDocument
    form_class = SkillDocumentForm
    template_name = 'jobs/skill_form.html'
    success_url = reverse_lazy('skill-list')

    def get_queryset(self):
        return SkillDocument.objects.filter(
            worker=self.request.user, status__in=('pending', 'rejected')
        )

    def form_valid(self, form):
        old_file = SkillDocument.objects.get(pk=self.object.pk).document

        # it must be checked again
        form.instance.status = 'pending'
        form.instance.reject_reason = ''
        form.instance.reviewed_by = None
        form.instance.reviewed_at = None

        response = super().form_valid(form)

        if 'document' in form.changed_data:
            old_file.delete(save=False)                # remove the replaced file from the disk
        notify_reviewers(self.object, resent=True)
        messages.success(self.request, 'Document sent for review again.')
        return response


class SkillDeleteView(SkillWorkerMixin, DeleteView):

    model = SkillDocument
    template_name = 'jobs/skill_delete.html'
    success_url = reverse_lazy('skill-list')

    def get_queryset(self):
        return SkillDocument.objects.filter(worker=self.request.user)

    def form_valid(self, form):
        self.object.document.delete(save=False)        # remove the file too
        messages.success(self.request, 'Document deleted.')
        return super().form_valid(form)


# The file itself. It is in a private folder, so ONLY this view can give it out:
# to the owner, to staff who may view skill documents, and (approved ones only)
# to users who may see the worker's profile.
@login_required
def skill_file(request, pk):

    skill = get_object_or_404(SkillDocument, pk=pk)

    allowed = (
        skill.worker_id == request.user.pk
        or request.user.has_perm('jobs.view_skilldocument')
        or (skill.status == 'approved' and skill.category_id
            and can_see_worker(request.user, skill.worker))
    )
    if not allowed:
        raise Http404                                  # nobody else learns that it exists

    try:
        return FileResponse(skill.document.open('rb'))
    except FileNotFoundError:
        raise Http404


# The NID: only the worker who owns it and staff who may view worker documents.
@login_required
def nid_file(request, pk):

    info = get_object_or_404(Userinfo.objects.select_related('users'), pk=pk)

    if info.users_id != request.user.pk:
        if not request.user.has_perm('jobs.view_userinfo'):
            raise Http404
        if info.users.is_superuser and not request.user.is_superuser:
            raise Http404

    if not info.nid_document:
        raise Http404

    try:
        return FileResponse(info.nid_document.open('rb'))
    except FileNotFoundError:
        raise Http404


# What a customer sees about a worker. No NID, phone or home address here.
class WorkerProfileView(LoginRequiredMixin, DetailView):

    template_name = 'jobs/worker_profile.html'
    context_object_name = 'worker'

    def get_object(self, queryset=None):
        worker = get_object_or_404(get_user_model(), pk=self.kwargs['pk'])
        if not can_see_worker(self.request.user, worker):
            raise Http404
        return worker

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['info'] = Userinfo.objects.filter(users=self.object).first()
        context['documents'] = approved_documents(self.object).order_by('category__name', '-id')
        # "Back to the service" when the visitor came from one
        source = self.request.GET.get('from', '')
        context['back_job'] = (Job.objects.filter(pk=source, posted_by=self.object).first()
                               if source.isdigit() else None)
        context['services'] = (
            Job.objects.visible()
            .filter(posted_by=self.object)
            .prefetch_related('categories', APPROVED_SKILLS)
        )
        return context


# Posting and updating need at least one verified category
class VerifiedWorkerMixin:

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if (user.is_authenticated and user.role == 'worker'
                and not SkillDocument.objects.filter(
                    worker=user, status='approved', category__is_active=True
                ).exists()):
            messages.error(
                request,
                'You can post a service after a Skill Reviewer approves a skill document.',
            )
            return redirect('skill-list')
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['worker'] = self.request.user
        return kwargs


# The "price options" rows of the post / update page (1200 sq ft = 200, 1500 sq ft = 300).
# Both views below use it, so the code is written only once.
class PriceOptionsMixin:

    def get_options(self):
        # build the formset once per request and reuse it
        if not hasattr(self, '_options'):
            # the rows are read only when the page really sent them
            sent = 'options-TOTAL_FORMS' in self.request.POST
            self._options = PriceOptionFormSet(
                self.request.POST if sent else None,
                instance=self.object,
            )
        return self._options

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['options'] = self.get_options()
        return context

    def form_valid(self, form):

        options = self.get_options()

        # a bad row: show the page again with the messages, save nothing
        if options.is_bound and not options.is_valid():
            return self.form_invalid(form)

        response = super().form_valid(form)          # saves the job

        if options.is_bound:
            options.instance = self.object           # the job now exists
            options.save()

        # the price shown on cards is the cheapest option
        cheapest = self.object.options.order_by('price').first()
        if cheapest:
            self.object.salary = cheapest.price
            self.object.save(update_fields=['salary'])

        return response


class JobCreateView(VerifiedWorkerMixin, PriceOptionsMixin, LoginRequiredMixin, UserPassesTestMixin, CreateView):

    model = Job
    form_class = JobForm
    template_name = 'jobs/job_form.html'

    success_url = reverse_lazy('myjobs')

    def test_func(self):
        return self.request.user.role == 'worker'

    def form_valid(self, form):

        form.instance.posted_by = self.request.user
        form.instance.review_status = 'pending'

        response = super().form_valid(form)
        if response.status_code == 302:               # saved
            send_for_review(self.request, self.object)
        return response


class JobUpdateView(VerifiedWorkerMixin, PriceOptionsMixin, LoginRequiredMixin, UserPassesTestMixin, UpdateView):

    model = Job
    form_class = JobForm
    template_name = 'jobs/job_form.html'

    success_url = reverse_lazy('myjobs')

    def form_valid(self, form):
        # what the service IS changed (or it was rejected): check it again.
        # A new price or location alone needs no review.
        options = self.get_options()
        again = (
            self.object.review_status == 'rejected'
            or bool({'title', 'description', 'categories', 'image', 'c_name'} & set(form.changed_data))
            or (options.is_bound and any('label' in f.changed_data for f in options.forms))
        )
        if again:
            form.instance.review_status = 'pending'
            form.instance.review_reason = ''

        response = super().form_valid(form)
        if again and response.status_code == 302:
            send_for_review(self.request, self.object)
        return response

    def test_func(self):
        return self.request.user.role == 'worker'

    def get_queryset(self):

        return Job.objects.filter(
            posted_by=self.request.user
        )


# Apply for a job. The customer gives the address FIRST:
# the Application is saved only after the address form is valid.








# The jobs I applied to
# My cart: every service I added, with the total price
# Step 1: Add to cart. The Application row IS the cart item.
@login_required
def apply_for_job(request, pk):

    job = get_object_or_404(Job.objects.visible(), pk=pk)

    if job.posted_by == request.user:
        messages.error(request, 'You cannot apply to your own job.')
        return redirect('job-details', pk=pk)

    if request.user.role not in ('customer', 'worker'):
        messages.error(request, 'Only customers and workers can apply.')
        return redirect('job-details', pk=pk)

    if request.method == 'POST':
        # which size / package did the customer choose?
        options = job.options.all()

        if options:
            chosen = options.filter(pk=request.POST.get('option') or 0).first()

            if chosen is None:
                messages.error(request, 'Please choose one of the options first.')
                return redirect('job-details', pk=pk)

            label, price = chosen.label, chosen.price
        else:
            label, price = '', job.salary           # a service with one fixed price

        # get_or_create: a second click finds the old application instead of making a copy
        # "defaults" are used only when a new row is made
        application, created = Application.objects.get_or_create(
            job=job, applicant=request.user, status='cart',
            defaults={'option_label': label, 'price': price},
        )
        if created:
            messages.success(request, 'Added to your cart.')
        else:
            messages.info(request, 'This service is already in your cart.')
        return redirect('cart')

    return redirect('job-details', pk=pk)
# Remove one service from my cart (only items still in the cart)
@login_required
def remove_from_cart(request, pk):

    item = get_object_or_404(
        Application, pk=pk, applicant=request.user, status='cart'
    )

    if request.method == 'POST':
        item.delete()
        messages.success(request, 'Removed from your cart.')

    return redirect('cart')

class CartView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/cart.html'
    context_object_name = 'cart_items'

    def get_queryset(self):
        return (
            Application.objects
            .filter(applicant=self.request.user, status='cart')
            .select_related('job')
            .order_by('-date_applied')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # each item has its own price (the option the customer chose)
        context['total_price'] = sum(item.amount for item in context['cart_items'])
        return context


# Step 3: the Booking page (checkout): saved address + price + confirm.
# Step 3: the Booking page (checkout): saved address + price + confirm.
@login_required
def booking(request, pk):

    # only the person who applied can open their own booking
    app = get_object_or_404(Application, pk=pk, applicant=request.user)

    if app.status != 'cart':
        messages.info(request, 'You already sent this booking.')
        return redirect('my-applications')

    # the worker was suspended or lost verification after the service went into the cart
    if not Job.objects.visible().filter(pk=app.job_id).exists():
        messages.error(request, 'This service is not available any more.')
        return redirect('cart')

    # the user's saved address, or None if he has not added one yet
    address = DeliveryAddress.objects.filter(user=request.user).first()

    if request.method == 'POST':

        # no address yet: send him to the address form first
        if address is None:
            messages.warning(request, 'Please add your service address first.')
            return redirect('address-edit', pk=app.pk)

        # which button was pressed? ("book" or "pay")
        action = request.POST.get('action')

        if action == 'book':
            try:
                when = forms.DateTimeField().clean(request.POST.get('scheduled_for', ''))
                problem = schedule_problem(app.job.posted_by, when)
            except forms.ValidationError:
                problem = 'Choose the date and time you need the service.'
            if problem:
                messages.error(request, problem)
                return redirect('booking', pk=app.pk)
 
            with transaction.atomic():
                # lock the service: two customers cannot take it at the same moment
                job = Job.objects.select_for_update().get(pk=app.job_id)
                if not Job.objects.visible().filter(pk=job.pk).exists():
                    messages.error(request, 'Someone else has just booked this service.')
                    return redirect('cart')
                app.status, app.scheduled_for = 'pending', when
                app.save()
                job.sync_status()

            what = app.job.title + (f' ({app.option_label})' if app.option_label else '')
            Notification.send(
                app.job.posted_by, 'booking',
                f'{request.user.username} asks to book {what} for ৳{app.amount.normalize():f}.',
                reverse('worker-dashboard'),
            )
            tell(request.user, app, 'Your booking is pending', 'my-applications')
            messages.success(request, 'Request sent. It is pending until the worker confirms.')
            return redirect('my-applications')

        if action == 'pay':
            # payment will be added here later
            messages.info(request, 'Online payment is coming soon. Please use Book now.')

    return render(request, 'jobs/booking.html', {
        'application': app,
        'job': app.job,
        'address': address,
        'worker_profile': getattr(app.job.posted_by, 'profile', None),
        'earliest': timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
    })


def schedule_problem(worker, when):
    """Why this time cannot be booked, or '' when it can."""
    if when <= timezone.now():
        return 'Choose a time in the future.'
    profile = getattr(worker, 'profile', None)
    if profile is None:
        return ''
    local = timezone.localtime(when)
    day = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')[local.weekday()]
    if profile.day_keys and day not in profile.day_keys:
        return f'The worker works on: {profile.work_days_text}.'
    if profile.work_from and not profile.work_from <= local.time() <= profile.work_to:
        return f'The worker works from {profile.work_from:%H:%M} to {profile.work_to:%H:%M}.'
    return ''
 
 
def tell(person, app, start, page):
    Notification.send(person, 'booking', f'{start}: {app.job.title}.', reverse(page))
 
 
# The worker answers or finishes; the customer can cancel while it is pending.
# action: (status before, status after)
BOOKING_STEPS = {
    'confirm': ('pending', 'booked'),
    'decline': ('pending', 'cancelled'),
    'done': ('booked', 'completed'),
    'cancel': ('pending', 'cancelled'),
}
 
 
@login_required
@require_POST
def booking_action(request, pk, action):
    if action not in BOOKING_STEPS:
        raise Http404
    before, after = BOOKING_STEPS[action]
    # "cancel" belongs to the customer, the other three to the owner of the service
    owner = {'applicant': request.user} if action == 'cancel' else {'job__posted_by': request.user}
    back = 'my-applications' if action == 'cancel' else 'worker-dashboard'
 
    with transaction.atomic():
        app = get_object_or_404(Application.objects.select_related('job'), pk=pk, **owner)
        job = Job.objects.select_for_update().get(pk=app.job_id)
        app.refresh_from_db()
        if app.status != before:
            messages.error(request, 'This booking has already changed.')
            return redirect(back)
        app.status = after
        app.save(update_fields=['status'])
        if action == 'done':
            job.status = 'done'
            job.save(update_fields=['status'])
        job.sync_status()
 
    if action == 'cancel':
        tell(job.posted_by, app, f'{request.user.username} cancelled the request', 'worker-dashboard')
    else:
        words = {'confirm': 'Your booking is confirmed',
                 'decline': 'The worker declined your request',
                 'done': 'Your booking is marked as completed'}
        tell(app.applicant, app, words[action], 'my-applications')
    messages.success(request, 'Saved.')
    return redirect(back)
 
 
@login_required
@require_POST
def repost_job(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user, status='done')
    job.status = 'open'
    job.save(update_fields=['status'])
    messages.success(request, 'Your service is open again.')
    return redirect('myjobs')
 
 
class WorkerDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'jobs/worker_dashboard.html'
 
    def test_func(self):
        return self.request.user.role == 'worker'
 
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        mine = (Application.objects.filter(job__posted_by=self.request.user)
                .select_related('job', 'applicant__address').order_by('scheduled_for', 'id'))
        context['groups'] = [
            ('Waiting for your answer', 'pending', mine.filter(status='pending')),
            ('Booked', 'booked', mine.filter(status='booked')),
            ('Completed', 'completed', mine.filter(status='completed')),
        ]
        context['reposts'] = Job.objects.filter(posted_by=self.request.user, status='done')
        return context
 
 
# Add or edit the saved address, then go back to the Booking page.
@login_required
def address_edit(request, pk):

    app = get_object_or_404(Application, pk=pk, applicant=request.user)

    # None the first time, the saved row after that
    address = DeliveryAddress.objects.filter(user=request.user).first()

    if request.method == 'POST':
        form = DeliveryAddressForm(request.POST, instance=address)
        if form.is_valid():
            address = form.save(commit=False)   # build it, do not save yet
            address.user = request.user         # connect it to the user
            address.save()
            messages.success(request, 'Address saved.')
            return redirect('booking', pk=app.pk)
    else:
        form = DeliveryAddressForm(instance=address)

    return render(request, 'jobs/address_form.html', {
        'form': form,
        'application': app,
        'job': app.job,
    })


# Taken services: everything I have booked so far
# Taken services: everything I have booked so far
class MyApplicationsView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/my_applications.html'
    context_object_name = 'my_applications'

    def get_queryset(self):
        return (
            Application.objects
            .filter(applicant=self.request.user)
            .exclude(status='cart')
            .select_related('job')
            .order_by('-date_applied')
        )
    
# People who applied to ONE of my jobs (only the job's owner can open it)
class JobApplicantsView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/job_applicants.html'
    context_object_name = 'applications'

    def get_queryset(self):
        # 404 if the job does not exist or belongs to somebody else
        self.job = get_object_or_404(
            Job, pk=self.kwargs['pk'], posted_by=self.request.user
        )
        return (
            Application.objects
            .filter(job=self.job)
            .exclude(status='cart')
            .select_related('applicant__address')
            .order_by('-date_applied')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['job'] = self.job
        return context


# My posted jobs
class workerJobview(LoginRequiredMixin, ListView):
    model = Job
    template_name = 'jobs/my_jobs.html'
    context_object_name = 'my_jobs'

    def get_queryset(self):
        return Job.objects.filter(posted_by=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['listed_ids'] = set(
            self.get_queryset().visible().values_list('pk', flat=True)
        )
        return context


class JobDeleteView(LoginRequiredMixin, DeleteView):
    model = Job
    template_name = 'jobs/job_delete.html'
    success_url = reverse_lazy('myjobs')

    def get_queryset(self):
        return Job.objects.filter(posted_by=self.request.user)

    def form_valid(self, form):
        # a customer is waiting for this one
        if self.object.status in ('pending', 'booked'):
            messages.error(self.request, 'Answer or finish the booking before you delete this service.')
            return redirect('worker-dashboard')
        return super().form_valid(form)
 


    