from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from core.models import AuditLog, Notification
from django.contrib import messages
from django.views.generic import DetailView, ListView, UpdateView, CreateView, DeleteView
from .forms import BookingReviewForm, DeliveryAddressForm, JobForm, PriceOptionFormSet, SkillDocumentForm, UserInfoForm, skill_formset
from .models import Application, BookingReview, Category, DeliveryAddress, Job, Payment, SkillDocument, Userinfo
from django.db import IntegrityError
from django.db.models import Avg, Case, Count, IntegerField, Prefetch, Q, When
from django.views import View
from django import forms
from django.db import transaction
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView
from django.contrib.auth import get_user_model
import uuid
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt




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
    missing = ', '.join(category.name for category in job.unproved_categories)
    if missing:
        messages.warning(request, f'Hidden for now: add a skill document for {missing}. '
                                  'Customers see the service after that document is approved.')


def can_see_worker(viewer, worker):
    """Who may open a worker's profile and approved documents."""
    if not viewer.is_authenticated or worker.role != 'worker':
        return False
    if viewer == worker or viewer.has_perm('jobs.view_skilldocument'):
        return True
    return worker.is_active and (
        Job.objects.public().filter(posted_by=worker).exists()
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

        # every public service of an active worker: Open, Assigned or Completed (the card shows which).
        # Only the open ones can be added to the cart.
        jobs = (
            Job.objects.public()
            .select_related('posted_by')
            .prefetch_related('categories', APPROVED_SKILLS)
            .annotate(closed=Case(When(status='open', then=0), default=1, output_field=IntegerField()))
            .order_by('closed', '-date_posted', '-id')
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
            jobs = jobs.order_by('closed', SORT_CHOICES[sort], '-id')    # open services stay first

        return jobs
    


# Show individual job details
class JobDetailsView(DetailView):

    model = Job
    template_name = 'jobs/job_details.html'
    context_object_name = 'job'

    def get_queryset(self):
        # a hidden service gives 404, also when the address is typed by hand.
        # Exceptions: its owner, and a customer who already booked it.
        allowed = Q(pk__in=Job.objects.public().values('pk'))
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

        context['is_listed'] = Job.objects.visible().filter(pk=self.object.pk).exists()     # can be booked now

        # what earlier customers said (this stays under the service when the worker reposts it)
        reviews = BookingReview.objects.filter(application__job=self.object)
        context['reviews'] = reviews.select_related('application__applicant')[:20]
        context['rating'] = reviews.aggregate(average=Avg('rating'), total=Count('id'))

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


# Add one or several documents on ONE page. Each one starts as "pending".
# The page shows one row; the worker presses "Add another document" for more rows
# (up to the limit of 10 documents in total) and sends them all with ONE button.
class SkillCreateView(SkillWorkerMixin, View):

    template_name = 'jobs/skill_add.html'

    def dispatch(self, request, *args, **kwargs):
        # stop a worker who already has the maximum (the page is not even shown)
        if request.user.is_authenticated and request.user.role == 'worker':
            self.slots = MAX_SKILL_DOCS - SkillDocument.objects.filter(worker=request.user).count()
            if self.slots <= 0:
                messages.error(request, f'You can keep up to {MAX_SKILL_DOCS} skill documents. Delete one first.')
                return redirect('skill-list')
        return super().dispatch(request, *args, **kwargs)

    def page(self, request, formset):
        return render(request, self.template_name, {
            'formset': formset,
            'slots': self.slots,
            'max_docs': MAX_SKILL_DOCS,
            'categories': Category.objects.filter(is_active=True),
            'chosen': request.POST.get('category') or request.GET.get('category', ''),
        })

    def get(self, request):
        # "Add another" on one kind of work preselects it
        chosen = request.GET.get('category', '')
        initial = [{'category': chosen}] if chosen.isdigit() else []
        FormSet = skill_formset(self.slots)
        return self.page(request, FormSet(queryset=SkillDocument.objects.none(), initial=initial))

    def post(self, request):
        FormSet = skill_formset(self.slots)
        data = request.POST.copy()
        category = data.get('category', '')
        if category:                                  # chosen once, used by every filled row
            for i in range(self.slots):
                row = f'form-{i}-'
                if data.get(row + 'title') or data.get(row + 'details') or request.FILES.get(row + 'document'):
                    data[row + 'category'] = category
        formset = FormSet(data, request.FILES, queryset=SkillDocument.objects.none())

        if not formset.is_valid():
            return self.page(request, formset)

        # only the rows the worker really filled in (an untouched row is ignored)
        documents = formset.save(commit=False)
        if not documents:
            messages.error(request, 'Fill in at least one document.')
            return self.page(request, FormSet(queryset=SkillDocument.objects.none()))

        for document in documents:
            document.worker = request.user          # the status stays "pending" (the default)
            document.save()
            notify_reviewers(document)

        if len(documents) == 1:
            messages.success(request, 'Document sent for review.')
        else:
            messages.success(request, f'{len(documents)} documents sent for review.')
        return redirect('skill-list')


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
            Job.objects.public()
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

            # an optional offer: "I will pay this much instead of the listed price"
            offer, problem = read_offer(request.POST.get('offer', ''), app.amount)
            if problem:
                messages.error(request, problem)
                return redirect('booking', pk=app.pk)

            with transaction.atomic():
                # lock the service: two customers cannot take it at the same moment
                job = Job.objects.select_for_update().get(pk=app.job_id)
                if not Job.objects.visible().filter(pk=job.pk).exists():
                    messages.error(request, 'Someone else has just booked this service.')
                    return redirect('cart')
                app.status, app.scheduled_for, app.offer_price = 'pending', when, offer
                app.save()
                job.sync_status()

            what = app.job.title + (f' ({app.option_label})' if app.option_label else '')
            price = f'for ৳{app.amount.normalize():f}'
            if offer:
                price = f'and offers ৳{offer.normalize():f} (listed: ৳{app.amount.normalize():f})'
            Notification.send(
                app.job.posted_by, 'offer' if offer else 'booking',
                f'{request.user.username} asks to book {what} {price}.',
                reverse('worker-dashboard'),
            )
            tell(request.user, app, 'Your booking is pending', 'my-applications')
            messages.success(request, 'Request sent. It is pending until the worker confirms.')
            return redirect('my-applications')

        if action == 'pay':
            # you pay AFTER the worker confirms (so nobody has to be refunded)
            messages.info(request, 'Send the request with Book now. When the worker confirms, you pay 20% as an advance on your booking page.')

    return render(request, 'jobs/booking.html', {
        'application': app,
        'job': app.job,
        'address': address,
        'worker_profile': getattr(app.job.posted_by, 'profile', None),
        'earliest': timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
    })


def read_offer(text, listed):
    """The customer's offer as a Decimal (or None for "no offer") and a problem text ('' when fine)."""
    text = text.strip()
    if not text:
        return None, ''
    try:
        offer = Decimal(text)
        if not offer.is_finite():                    # "nan" and "inf" are not prices
            raise InvalidOperation
        offer = offer.quantize(Decimal('0.01'))      # a huge number like 1e99 fails here too
    except InvalidOperation:
        return None, 'Write your offer as a number, for example 450.'
    smallest = (listed / 2).quantize(Decimal('0.01'))
    if offer < smallest:
        return None, f'Your offer must be at least half of the listed price (৳{smallest.normalize():f}).'
    if offer > Decimal('99999999'):
        return None, 'That offer is too big.'
    # the same as the listed price is not an offer
    return (None if offer == listed else offer), ''


def schedule_problem(worker, when):
    """Why this time cannot be booked, or '' when it can."""
    if when <= timezone.now():
        return 'Choose a time in the future.'
    if Application.clashes(worker, when).exists():
        return (f'The worker already has a job near that time. '
                f'Choose a time at least {Application.SLOT_HOURS} hours before or after.')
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


def tell(person, app, start, page, args=()):
    Notification.send(person, 'booking', f'{start}: {app.job.title}.', reverse(page, args=args))


# The worker answers or finishes; the customer can cancel while it is pending.
# action: (status before, status after)
BOOKING_STEPS = {
    'confirm': ('pending', 'booked'),
    'decline': ('pending', 'cancelled'),
    'done': ('booked', 'completed'),
    'cancel': ('pending', 'cancelled'),
    'accept-counter': ('pending', 'booked'),       # the customer accepts the worker's price
}


@login_required
@require_POST
def booking_action(request, pk, action):
    if action not in BOOKING_STEPS:
        raise Http404
    before, after = BOOKING_STEPS[action]
    # "cancel" and "accept-counter" belong to the customer, the others to the owner of the service
    by_customer = action in ('cancel', 'accept-counter')
    owner = {'applicant': request.user} if by_customer else {'job__posted_by': request.user}
    back = 'my-applications' if by_customer else 'worker-dashboard'

    with transaction.atomic():
        app = get_object_or_404(Application.objects.select_related('job'), pk=pk, **owner)
        job = Job.objects.select_for_update().get(pk=app.job_id)
        app.refresh_from_db()
        if app.status != before:
            messages.error(request, 'This booking has already changed.')
            return redirect(back)
        if after == 'booked':
            # Two customers can ask for the same time, but only one can be confirmed.
            # Locking the worker's row makes a second confirmation wait, so it sees the first one.
            get_user_model().objects.select_for_update(no_key=True).get(pk=job.posted_by_id)
            if Application.clashes(job.posted_by, app.scheduled_for, skip=app.pk).exists():
                messages.error(request, f'The worker already has a confirmed job within {Application.SLOT_HOURS} hours '
                                        'of this time, so this request cannot be confirmed.')
                return redirect(back)
        if action == 'accept-counter':
            if not app.counter_price:
                messages.error(request, 'The worker has not sent a new price.')
                return redirect(back)
            app.price = app.counter_price
        # the 20% advance comes first (online or cash), only then can the work be finished
        if action == 'done' and not app.advance_paid:
            messages.error(request, 'The 20% advance is not paid yet. Take it in cash and press "Cash received", '
                                    'or wait for the online payment.')
            return redirect(back)
        app.status = after
        if action == 'confirm':
            app.counter_price = None             # the worker took the customer's side of the deal
            if app.offer_price:
                app.price = app.offer_price      # confirming = accepting the offer: this is now the agreed price
        app.save(update_fields=['status', 'price', 'counter_price'])
        if action == 'done':
            job.status = 'done'
            job.save(update_fields=['status'])
        job.sync_status()

    if action == 'cancel':
        tell(job.posted_by, app, f'{request.user.username} cancelled the request', 'worker-dashboard')
    elif action == 'accept-counter':
        tell(job.posted_by, app, f'{request.user.username} accepted your price', 'worker-dashboard')
    else:
        words = {'confirm': 'Your booking is confirmed',
                 'decline': 'The worker declined your request',
                 'done': 'Your booking is marked as completed'}
        if action == 'decline' and app.offer_price:
            words['decline'] = 'The worker declined your request and your offer'
        if action == 'confirm':
            words['confirm'] = f'Your booking is confirmed. Please pay the 20% advance (৳{app.advance_due.normalize():f})'
        if action in ('confirm', 'done'):
            tell(app.applicant, app, words[action], 'booking-detail', (app.pk,))
        else:
            tell(app.applicant, app, words[action], 'my-applications')
    messages.success(request, 'Saved.')
    return redirect(back)


# The worker answers a pending request with a message and / or a different price.
@login_required
@require_POST
def counter_offer(request, pk):
    with transaction.atomic():
        app = get_object_or_404(
            Application.objects.select_for_update().select_related('job', 'applicant'),
            pk=pk, job__posted_by=request.user,
        )
        if app.status != 'pending':
            messages.error(request, 'This booking has already changed.')
            return redirect('worker-dashboard')

        reply = request.POST.get('reply', '').strip()[:300]
        text = request.POST.get('price', '').strip()
        price = None
        if text:
            try:
                price = Decimal(text).quantize(Decimal('0.01'))
                if not 0 < price <= Decimal('99999999'):
                    raise InvalidOperation
            except InvalidOperation:
                messages.error(request, 'Write your price as a number above zero.')
                return redirect('worker-dashboard')
        if not reply and price is None:
            messages.error(request, 'Write a message or a new price.')
            return redirect('worker-dashboard')

        app.worker_reply, app.counter_price = reply, price
        app.save(update_fields=['worker_reply', 'counter_price'])

    what = f'offers a new price of ৳{price.normalize():f}' if price is not None else 'replied to your request'
    Notification.send(app.applicant, 'offer', f'{request.user.username} {what}: {app.job.title}.',
                      reverse('booking-detail', args=[app.pk]))
    messages.success(request, 'Your reply was sent to the customer.')
    return redirect('worker-dashboard')


# Printable invoice: only the customer and the worker of an accepted booking.
@login_required
def invoice(request, pk):
    app = get_object_or_404(
        Application.objects.select_related('job__posted_by', 'applicant').prefetch_related('payments'),
        Q(applicant=request.user) | Q(job__posted_by=request.user),
        pk=pk, status__in=('booked', 'completed'),
    )
    return render(request, 'jobs/invoice.html', {
        'app': app,
        'job': app.job,
        'address': DeliveryAddress.objects.filter(user=app.applicant).first(),
        'payments': [p for p in app.payments.all() if p.status == 'paid'],
    })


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
                .select_related('job', 'applicant__address', 'review').prefetch_related('payments')
                .order_by('scheduled_for', 'id'))
        # one query for all bookings, then sort them into lists with plain Python
        rows = list(mine.filter(status__in=('pending', 'booked', 'completed')))
        pending = [a for a in rows if a.status == 'pending']
        booked = [a for a in rows if a.status == 'booked']
        completed = [a for a in rows if a.status == 'completed'][::-1]      # newest first
        dues = [a for a in rows if a.due_kind]                              # money to collect now
        context['groups'] = [
            ('New requests', 'pending', pending),
            ('Jobs to do', 'booked', booked),
            ('Payments due', 'due', dues),
            ('Finished', 'completed', completed),
        ]
        # the tab that opens first: the first list that has something in it
        context['first_tab'] = next((key for _, key, found in context['groups'] if found), 'pending')
        context['money'] = {
            'received': sum(a.paid_total for a in rows),
            'due': sum(a.due_now for a in dues),
            # agreed money that comes later: the rest of the jobs that are not finished
            'later': sum(a.balance - a.due_now for a in booked),
        }
        context['history'] = (Payment.objects
                              .filter(application__job__posted_by=self.request.user, status='paid')
                              .select_related('application__job', 'application__applicant')
                              .order_by('-paid_at', '-id')[:10])
        context['reposts'] = Job.objects.filter(posted_by=self.request.user, status='done')
        reviews = BookingReview.objects.filter(application__job__posted_by=self.request.user)
        context['rating'] = reviews.aggregate(average=Avg('rating'), total=Count('id'))
        return context


# ---------------------------------------------------------------------------
# Online payment with SSLCommerz (sandbox = test money).
#
# WHEN does the customer pay?  After the worker has confirmed the booking
# (status "booked"). That way nobody ever has to be refunded for a declined request.
#
# The flow, in 4 steps:
#   1. On "My Taken Services" the customer presses "Pay now". pay_booking() saves a Payment row
#      (status pending), asks SSLCommerz for a payment page and sends the customer there.
#   2. The customer pays on the SSLCommerz page (it is not our page).
#   3. SSLCommerz sends the customer's browser back to payment_success / payment_fail /
#      payment_cancel on our site.
#   4. payment_success() does NOT believe the browser. It asks SSLCommerz directly
#      "is this payment really valid, and is the amount right?" and only then marks it paid.
# ---------------------------------------------------------------------------
def sslcommerz_urls():
    # the sandbox and the real (live) server have different addresses
    host = 'sandbox.sslcommerz.com' if settings.SSLCOMMERZ_SANDBOX else 'securepay.sslcommerz.com'
    return (
        f'https://{host}/gwprocess/v4/api.php',
        f'https://{host}/validator/api/validationserverAPI.php',
    )


# The customer's page for one booking: price, progress, payments, review.
@login_required
def booking_detail(request, pk):

    app = get_object_or_404(
        Application.objects.select_related('job__posted_by').prefetch_related('payments'),
        pk=pk, applicant=request.user,
    )
    if app.status == 'cart':
        return redirect('booking', pk=app.pk)

    review = getattr(app, 'review', None)          # None until the customer writes one

    # the review form exists only for a finished booking that has no review yet
    form = None
    if app.status == 'completed' and review is None:
        form = BookingReviewForm(request.POST or None)
        if request.method == 'POST' and form.is_valid():
            new = form.save(commit=False)
            new.application = app
            try:
                with transaction.atomic():
                    new.save()
            except IntegrityError:                  # the button was pressed twice
                messages.info(request, 'You already wrote a review.')
                return redirect('booking-detail', pk=app.pk)
            Notification.send(
                app.job.posted_by, 'review',
                f'{request.user.username} gave you {new.rating} star{"s" if new.rating != 1 else ""} for {app.job.title}.',
                reverse('worker-dashboard'),
            )
            messages.success(request, 'Thank you for your review.')
            return redirect('booking-detail', pk=app.pk)

    steps = [
        ('Request sent', True),
        ('Worker confirmed', app.status in ('booked', 'completed')),
        (f'{Application.ADVANCE_PERCENT}% advance paid', app.advance_paid and app.status in ('booked', 'completed')),
        ('Work done', app.status == 'completed'),
        ('Fully paid', app.is_paid),
        ('Reviewed', review is not None),
    ]
    return render(request, 'jobs/booking_detail.html', {
        'app': app,
        'job': app.job,
        'review': review,
        'form': form,
        'steps': steps,
        'address': DeliveryAddress.objects.filter(user=request.user).first(),
        'payments': app.payments.all(),
        'can_pay_advance': app.status == 'booked' and not app.advance_paid,
        'can_pay_final': app.status == 'completed' and app.balance > 0,
        'advance_left': max(app.advance_due - app.paid_total, Decimal('0')),
        'cash_waiting': app.cash_waiting,
    })


@login_required
@require_POST
def pay_booking(request, pk, kind):

    # only the customer who made the booking can pay for it
    app = get_object_or_404(
        Application.objects.select_related('job').prefetch_related('payments'),
        pk=pk, applicant=request.user,
    )
    back = redirect('booking-detail', pk=app.pk)

    if kind == 'advance':
        if app.status != 'booked':
            messages.error(request, 'You can pay the advance after the worker has confirmed the booking.')
            return back
        if app.advance_paid:
            messages.info(request, 'The advance is already paid.')
            return back
        amount = app.advance_due - app.paid_total
    elif kind == 'final':
        if app.status != 'completed':
            messages.error(request, 'You can pay the rest after the worker has finished the work.')
            return back
        if app.balance <= 0:
            messages.info(request, 'This booking is already fully paid.')
            return back
        amount = app.balance
    else:
        raise Http404

    # CASH: nothing is paid online. We save a waiting row and tell the worker.
    # It counts as paid only when the worker presses "Cash received" (cash_received below).
    if request.POST.get('method') == 'cash':
        _, created = Payment.objects.get_or_create(
            application=app, kind=kind, method='cash', status='pending',
            defaults={'amount': amount, 'tran_id': f'CASH{app.pk}-{uuid.uuid4().hex[:12]}'},
        )
        if created:                                   # a second click tells nobody again
            Notification.send(
                app.job.posted_by, 'payment',
                f'{request.user.username} will pay ৳{amount.normalize():f} in cash for {app.job.title}. '
                'Press "Cash received" when you have the money.',
                reverse('worker-dashboard'),
            )
        messages.success(request, f'Give ৳{amount.normalize():f} to the worker. It counts when the worker confirms it.')
        return back

    if not settings.SSLCOMMERZ_STORE_ID or not settings.SSLCOMMERZ_STORE_PASSWORD:
        messages.error(request, 'Online payment is not set up yet.')
        return back

    address = DeliveryAddress.objects.filter(user=request.user).first()

    # our own number for this try. The random part makes it impossible to guess.
    payment = Payment.objects.create(
        application=app,
        kind=kind,
        tran_id=f'OJB{app.pk}-{uuid.uuid4().hex[:12]}',
        amount=amount,
    )

    session_url, _ = sslcommerz_urls()
    data = {
        'store_id': settings.SSLCOMMERZ_STORE_ID,
        'store_passwd': settings.SSLCOMMERZ_STORE_PASSWORD,
        'total_amount': str(payment.amount),
        'currency': 'BDT',
        'tran_id': payment.tran_id,
        # where SSLCommerz sends the customer's browser back to
        'success_url': request.build_absolute_uri(reverse('payment-success')),
        'fail_url': request.build_absolute_uri(reverse('payment-fail')),
        'cancel_url': request.build_absolute_uri(reverse('payment-cancel')),
        'cus_name': (address.full_name if address else request.user.username)[:50],
        # SSLCommerz refuses an email longer than 50 characters
        'cus_email': request.user.email if 0 < len(request.user.email) <= 50 else 'customer@example.com',
        'cus_add1': (address.address[:50] if address else '') or 'Dhaka',
        'cus_city': address.city if address else 'Dhaka',
        'cus_postcode': '1000',
        'cus_country': 'Bangladesh',
        'cus_phone': address.phone if address else '01700000000',
        'shipping_method': 'NO',
        'product_name': (app.job.title[:80] + (' - advance' if kind == 'advance' else ' - balance')),
        'product_category': 'Service',
        'product_profile': 'general',
    }

    try:
        reply = requests.post(session_url, data=data, timeout=20).json()
    except (requests.RequestException, ValueError):
        reply = {}

    if reply.get('status') == 'SUCCESS' and reply.get('GatewayPageURL'):
        return redirect(reply['GatewayPageURL'])

    payment.status = 'failed'
    payment.save(update_fields=['status'])
    messages.error(request, 'The payment page could not be opened. Please try again in a moment.')
    return back


# The worker got the money in his hand: "Cash received".
# Only the owner of the service can press it, and the AMOUNT is worked out here,
# never taken from the page, so nobody can type a different number.
@login_required
@require_POST
def cash_received(request, pk):
    with transaction.atomic():
        # the lock makes a double click safe: the second click waits, then finds nothing due
        app = get_object_or_404(
            Application.objects.select_for_update().select_related('job', 'applicant'),
            pk=pk, job__posted_by=request.user,
        )
        kind, amount = app.due_kind, app.due_now
        if not kind:
            messages.info(request, 'Nothing is due for this booking right now.')
            return redirect('worker-dashboard')

        # use the row the customer started with "I pay by cash", or make a new one
        payment = (
            Payment.objects.filter(application=app, kind=kind, method='cash', status='pending').first()
            or Payment(application=app, kind=kind, method='cash', tran_id=f'CASH{app.pk}-{uuid.uuid4().hex[:12]}')
        )
        payment.amount = amount
        payment.status = 'paid'
        payment.paid_at = timezone.now()
        payment.save()
        AuditLog.objects.create(actor=request.user, action='payment.cash_received', entity='Payment',
                                entity_id=payment.pk, details=f'{amount} BDT, booking {app.pk}')

    part = 'the 20% advance' if kind == 'advance' else 'the rest'
    Notification.send(
        app.applicant, 'payment',
        f'{request.user.username} received ৳{amount.normalize():f} in cash ({part}) for {app.job.title}. '
        'If you did not pay this, tell the worker.',
        reverse('booking-detail', args=[app.pk]),
    )
    messages.success(request, f'Saved: ৳{amount.normalize():f} received in cash.')
    return redirect('worker-dashboard')


# csrf_exempt: the browser comes back from ANOTHER website (SSLCommerz), so it cannot
# carry our CSRF token. That is safe here because this view changes nothing before it
# has asked SSLCommerz to confirm the payment.
@csrf_exempt
def payment_success(request):

    if request.method != 'POST':
        return redirect('my-applications')

    payment = (
        Payment.objects.select_related('application__job__posted_by', 'application__applicant')
        .filter(tran_id=request.POST.get('tran_id', '')).first()
    )
    if payment is None:
        messages.error(request, 'We could not find this payment.')
        return redirect('my-applications')

    app = payment.application

    # the page was reloaded or the browser sent it twice: do nothing a second time
    back = redirect('booking-detail', pk=app.pk)
    if payment.status == 'paid':
        return back

    # ask SSLCommerz directly. The data from the browser is NOT trusted.
    _, check_url = sslcommerz_urls()
    try:
        result = requests.get(check_url, params={
            'val_id': request.POST.get('val_id', ''),
            'store_id': settings.SSLCOMMERZ_STORE_ID,
            'store_passwd': settings.SSLCOMMERZ_STORE_PASSWORD,
            'format': 'json',
        }, timeout=20).json()
    except (requests.RequestException, ValueError):
        messages.error(request, 'We could not confirm your payment right now. If money was taken, contact support with this number: ' + payment.tran_id)
        return back

    try:
        paid_amount = Decimal(str(result.get('amount', '0')))
    except InvalidOperation:
        paid_amount = Decimal('0')

    good = (
        result.get('status') in ('VALID', 'VALIDATED')
        and result.get('tran_id') == payment.tran_id          # the same payment we started
        and paid_amount == payment.amount                     # nobody paid less
        and result.get('currency_type', 'BDT') == 'BDT'
    )
    if not good:
        payment.status = 'failed'
        payment.save(update_fields=['status'])
        messages.error(request, 'The payment could not be confirmed, so it was not counted.')
        return back

    payment.status = 'paid'
    payment.paid_at = timezone.now()
    payment.val_id = result.get('val_id', '')
    payment.bank_tran_id = result.get('bank_tran_id', '')
    payment.card_type = result.get('card_type', '')
    payment.save()
    # the customer first said "cash" and then paid online: the waiting cash row is not needed any more
    app.payments.filter(kind=payment.kind, method='cash', status='pending').update(status='cancelled')

    what = app.job.title + (f' ({app.option_label})' if app.option_label else '')
    amount = f'৳{payment.amount.normalize():f}'
    part = 'the 20% advance' if payment.kind == 'advance' else 'the rest'
    Notification.send(
        app.job.posted_by, 'payment',
        f'{app.applicant.username} paid {amount} ({part}) for {what}.',
        reverse('worker-dashboard'),
    )
    Notification.send(
        app.applicant, 'payment',
        f'Payment received: {amount} ({part}) for {what}.',
        reverse('booking-detail', args=[app.pk]),
    )
    messages.success(request, 'Payment received. Thank you!')
    return back


@csrf_exempt
def payment_fail(request):
    return payment_ended(request, 'failed', 'The payment failed. You were not charged. You can try again.')


@csrf_exempt
def payment_cancel(request):
    return payment_ended(request, 'cancelled', 'You cancelled the payment.')


def payment_ended(request, new_status, text):
    payment = None
    if request.method == 'POST':
        payment = Payment.objects.filter(tran_id=request.POST.get('tran_id', '')).first()
        # only a payment that is still waiting can become failed or cancelled
        if payment and payment.status == 'pending':
            payment.status = new_status
            payment.save(update_fields=['status'])
    messages.error(request, text)
    if payment:
        return redirect('booking-detail', pk=payment.application_id)
    return redirect('my-applications')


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
            .prefetch_related('payments')
            .order_by('-id')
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
            self.get_queryset().public().values_list('pk', flat=True)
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
        # deleting a service deletes its bookings, payments and reviews: keep that history
        if self.object.has_history:
            messages.error(self.request, 'This service has booking history, so it cannot be deleted.')
            return redirect('myjobs')
        return super().form_valid(form)



    
