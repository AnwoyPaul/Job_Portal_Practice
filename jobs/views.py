from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.contrib import messages
from django.views.generic import DetailView, ListView, UpdateView, CreateView, DeleteView
from .forms import DeliveryAddressForm, JobForm, UserInfoForm
from .models import Application, DeliveryAddress, Job, Userinfo
from django.db.models import Q, Sum


# Show available jobs
# Words that belong to each category link (used until Job gets a real category field)
CATEGORY_WORDS = {
    'home': ['clean', 'home', 'house', 'sweep'],
    'electrical': ['electric', 'wiring', 'fan', 'light', 'switch'],
    'plumbing': ['plumb', 'pipe', 'tap', 'leak', 'water'],
    'appliance': ['appliance', 'fridge', 'washing', 'ac ', 'repair'],
    'beauty': ['beauty', 'salon', 'shift', 'moving'],
}


# Show available jobs (search box and category links filter this list)
class JobListView(ListView):

    model = Job
    template_name = 'jobs/job_list.html'
    context_object_name = 'all_jobs'

    def get_queryset(self):
        jobs = Job.objects.all()

        # ?q=fan  -> the word may be in the title, description, location or name
        q = self.request.GET.get('q', '').strip()
        if q:
            jobs = jobs.filter(
                Q(title__icontains=q) |
                Q(description__icontains=q) |
                Q(location__icontains=q) |
                Q(c_name__icontains=q)
            )

        # ?category=plumbing -> any word of that category in title or description
        category = self.request.GET.get('category', '')
        if category in CATEGORY_WORDS:
            words = Q()
            for word in CATEGORY_WORDS[category]:
                words |= Q(title__icontains=word) | Q(description__icontains=word)
            jobs = jobs.filter(words)

        return jobs

# Show individual job details
class JobDetailsView(DetailView):

    model = Job
    template_name = 'jobs/job_details.html'
    context_object_name = 'job'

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


class JobCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):

    model = Job
    form_class = JobForm
    template_name = 'jobs/job_form.html'

    success_url = reverse_lazy('job-list')

    def test_func(self):
        return self.request.user.role == 'worker'

    def form_valid(self, form):

        form.instance.posted_by = self.request.user

        return super().form_valid(form)


class JobUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):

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


# Step 1: click Apply. This saves the Application, then opens the Booking page.
# Step 1: Add to cart. The Application row IS the cart item.
@login_required
def apply_for_job(request, pk):

    job = get_object_or_404(Job, pk=pk)

    if job.posted_by == request.user:
        messages.error(request, 'You cannot apply to your own job.')
        return redirect('job-details', pk=pk)

    if request.user.role not in ('customer', 'worker'):
        messages.error(request, 'Only customers and workers can apply.')
        return redirect('job-details', pk=pk)

    if request.method == 'POST':
        # get_or_create: a second click finds the old application instead of making a copy
        application, created = Application.objects.get_or_create(
            job=job, applicant=request.user
        )
        if created:
            messages.success(request, 'Added to your cart.')
        else:
            messages.info(request, 'This service is already in your cart.')
        return redirect('my-applications')

    return redirect('job-details', pk=pk)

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
        # "job__salary" follows the ForeignKey from Application to Job
        total = self.get_queryset().aggregate(total=Sum('job__salary'))['total']
        context['total_price'] = total or 0
        return context
# Step 3: the Booking page (checkout): saved address + price + confirm.
@login_required
def booking(request, pk):

    # only the person who applied can open their own booking
    app = get_object_or_404(Application, pk=pk, applicant=request.user)

    if app.status == 'booked':
        messages.info(request, 'This service is already booked.')
        return redirect('my-applications')

    # the user's saved address, or None if he has not added one yet
    address = DeliveryAddress.objects.filter(user=request.user).first()

    if request.method == 'POST':

        # no address yet: send him to the address form first
        if address is None:
            messages.error(request, 'Please add your service address first.')
            return redirect('address-edit', pk=app.pk)

        # which button was pressed? ("book" or "pay")
        action = request.POST.get('action')

        if action == 'book':
            app.status = 'booked'
            app.save()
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


# The jobs I applied to
# My cart: every service I added, with the total price
# Step 1: Add to cart. The Application row IS the cart item.
@login_required
def apply_for_job(request, pk):

    job = get_object_or_404(Job, pk=pk)

    if job.posted_by == request.user:
        messages.error(request, 'You cannot apply to your own job.')
        return redirect('job-details', pk=pk)

    if request.user.role not in ('customer', 'worker'):
        messages.error(request, 'Only customers and workers can apply.')
        return redirect('job-details', pk=pk)

    if request.method == 'POST':
        # get_or_create: a second click finds the old application instead of making a copy
        application, created = Application.objects.get_or_create(
            job=job, applicant=request.user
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
        # "job__salary" follows the ForeignKey from Application to Job
        total = self.get_queryset().aggregate(total=Sum('job__salary'))['total']
        context['total_price'] = total or 0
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