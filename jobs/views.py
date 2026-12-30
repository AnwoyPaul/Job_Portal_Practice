from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from core.models import Notification
from django.contrib import messages
from django.views.generic import DetailView, ListView, UpdateView, CreateView, DeleteView
from .forms import DeliveryAddressForm, JobForm, PriceOptionFormSet, SkillDocumentForm, UserInfoForm
from .models import Application, DeliveryAddress, Job, SkillDocument, Userinfo
from django.db.models import Prefetch, Q




# the approved skill documents of each poster, loaded once for all cards (used by user.is_verified)
APPROVED_SKILLS = Prefetch(
    'posted_by__skill_documents',
    queryset=SkillDocument.objects.filter(status='approved'),
    to_attr='approved_skills',
)

# a worker may keep at most this many skill documents
MAX_SKILL_DOCS = 10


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

        # services of a suspended worker are not shown
        jobs = (
            Job.objects.filter(posted_by__is_active=True)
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
        # a suspended worker's service gives 404, also when the address is typed by hand
        return Job.objects.filter(posted_by__is_active=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        # this user's cart row for this job, or None
        if user.is_authenticated:
            context['my_application'] = Application.objects.filter(
                job=self.object, applicant=user
            ).first()
        else:
            context['my_application'] = None

        # the sizes / packages the worker offers (empty list = one fixed price)
        context['price_options'] = self.object.options.all()

        # the skills a Skill Reviewer approved for this worker (the badge and the list on the page)
        context['verified_skills'] = (
            SkillDocument.objects
            .filter(worker=self.object.posted_by, status='approved')
            .select_related('category')
        )

        # other services that share a category with this one (shown on the left)
        context['similar_jobs'] = (
            Job.objects
            .filter(categories__in=self.object.categories.all(), posted_by__is_active=True)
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

    success_url = reverse_lazy('profile')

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
        # only MY documents
        return SkillDocument.objects.filter(worker=self.request.user).select_related('category')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_verified'] = self.request.user.is_verified
        context['can_add'] = len(context['skills']) < MAX_SKILL_DOCS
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

    def form_valid(self, form):
        form.instance.worker = self.request.user       # the status stays "pending" (the default)
        messages.success(self.request, 'Document sent for review.')
        return super().form_valid(form)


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
# to the worker who owns it, and to staff who may view skill documents.
@login_required
def skill_file(request, pk):

    skill = get_object_or_404(SkillDocument, pk=pk)

    if skill.worker_id != request.user.pk and not request.user.has_perm('jobs.view_skilldocument'):
        raise Http404                                  # nobody else learns that it exists

    try:
        return FileResponse(skill.document.open('rb'))
    except FileNotFoundError:
        raise Http404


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


class JobCreateView(PriceOptionsMixin, LoginRequiredMixin, UserPassesTestMixin, CreateView):

    model = Job
    form_class = JobForm
    template_name = 'jobs/job_form.html'

    success_url = reverse_lazy('job-list')

    def test_func(self):
        return self.request.user.role == 'worker'

    def form_valid(self, form):

        form.instance.posted_by = self.request.user

        return super().form_valid(form)


class JobUpdateView(PriceOptionsMixin, LoginRequiredMixin, UserPassesTestMixin, UpdateView):

    model = Job
    form_class = JobForm
    template_name = 'jobs/job_form.html'

    success_url = reverse_lazy('job-list')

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

    job = get_object_or_404(Job, pk=pk, posted_by__is_active=True)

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
            job=job, applicant=request.user,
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

    if app.status == 'booked':
        messages.info(request, 'This service is already booked.')
        return redirect('my-applications')

    # the worker was suspended after the service went into the cart
    if not app.job.posted_by.is_active:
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
            app.status = 'booked'
            app.save()

            # tell the worker who owns the service, and confirm to the customer
            what = app.job.title + (f' ({app.option_label})' if app.option_label else '')
            Notification.send(
                app.job.posted_by, 'booking',
                f'New booking: {request.user.username} booked {what} for ৳{app.amount.normalize():f}.',
                reverse('job-applicants', args=[app.job.pk]),
            )
            Notification.send(
                request.user, 'booking',
                f'Your booking for {what} is confirmed.',
                reverse('my-applications'),
            )

            messages.success(request, 'Booking confirmed.')
            return redirect('my-applications')

        if action == 'pay':
            # payment will be added here later
            messages.info(request, 'Online payment is coming soon. Please use Book now.')

    return render(request, 'jobs/booking.html', {
        'application': app,
        'job': app.job,
        'address': address,
    })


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
            .filter(applicant=self.request.user, status='booked')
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


class JobDeleteView(LoginRequiredMixin, DeleteView):
    model = Job
    template_name = 'jobs/job_delete.html'
    success_url = reverse_lazy('myjobs')

    def get_queryset(self):
        return Job.objects.filter(posted_by=self.request.user)


    