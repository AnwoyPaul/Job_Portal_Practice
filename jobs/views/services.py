"""Services (jobs): browse, details, post, edit, delete, repost."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Avg, Case, Count, F, IntegerField, Q, When
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from core.models import Notification

from ..forms import JobForm, PriceOptionFormSet
from ..models import Application, BookingReview, Job, SkillDocument, Userinfo
from .common import APPROVED_SKILLS, approved_documents, can_see_worker, reviewers, worker_desk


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


# ?sort=low / ?sort=high on the browse page (anything else = newest first)
SORT_CHOICES = {
    'low': 'salary',
    'high': '-salary',
    'rating': F('stars').desc(nulls_last=True),       # services without a review come last
}


def read_price(text):
    """A price from the address (?min=200), or None when it is empty or not a normal number."""
    try:
        price = Decimal(text.strip())
    except InvalidOperation:
        return None
    return price.quantize(Decimal('0.01')) if price.is_finite() and 0 <= price <= 99999999 else None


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
            .with_rating()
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

        # price, stars and area
        low, high = read_price(self.request.GET.get('min', '')), read_price(self.request.GET.get('max', ''))
        if low is not None:
            jobs = jobs.filter(salary__gte=low)
        if high is not None:
            jobs = jobs.filter(salary__lte=high)
        if self.request.GET.get('stars') in ('3', '4'):
            jobs = jobs.filter(stars__gte=int(self.request.GET['stars']))
        area = self.request.GET.get('area', '').strip()
        if area:
            jobs = jobs.filter(location__icontains=area)

        # Sort (price low to high, high to low). Default stays newest first.
        sort = self.request.GET.get('sort', '')

        if sort in SORT_CHOICES:
            jobs = jobs.order_by('closed', SORT_CHOICES[sort], '-id')    # open services stay first

        return jobs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        get = self.request.GET.get
        context['filtered'] = any(get(name) for name in ('q', 'category', 'min', 'max', 'stars', 'area'))
        # suggestions for the area box
        context['areas'] = Job.objects.public().order_by('location').values_list('location', flat=True).distinct()[:50]
        return context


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


@login_required
@require_POST
def repost_job(request, pk):
    job = get_object_or_404(Job, pk=pk, posted_by=request.user, status='done')
    job.status = 'open'
    job.save(update_fields=['status'])
    messages.success(request, 'Your service is open again.')
    return redirect('myjobs')


# My posted jobs
class workerJobview(LoginRequiredMixin, ListView):
    model = Job
    template_name = 'jobs/my_jobs.html'
    context_object_name = 'my_jobs'

    def get_queryset(self):
        return Job.objects.filter(posted_by=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(worker_desk(self.request.user))                # the sidebar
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
