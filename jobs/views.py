from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.contrib import messages
from django.views.generic import DetailView, ListView, UpdateView, CreateView, DeleteView
from .forms import DeliveryAddressForm, JobForm, UserInfoForm
from .models import Application, DeliveryAddress, Job, Userinfo


# Show available jobs
class JobListView(ListView):

    model = Job
    template_name = 'jobs/job_list.html'
    context_object_name = 'all_jobs'


# Show individual job details
class JobDetailsView(DetailView):

    model = Job
    template_name = 'jobs/job_details.html'
    context_object_name = 'job'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        # True if this logged-in user already applied to this job
        context['already_applied'] = (
            user.is_authenticated
            and Application.objects.filter(job=self.object, applicant=user).exists()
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
@login_required
def apply_for_job(request, pk):

    job = get_object_or_404(Job, pk=pk)

    if job.posted_by == request.user:
        messages.error(request, 'You cannot apply to your own job.')
        return redirect('job-details', pk=pk)

    if request.user.role not in ('customer', 'worker'):
        messages.error(request, 'Only customers and workers can apply.')
        return redirect('job-details', pk=pk)

    if Application.objects.filter(job=job, applicant=request.user).exists():
        messages.info(request, 'You already applied to this job.')
        return redirect('job-details', pk=pk)

    if request.method=='POST':
        Application ,_ = Application.objects.get_or_create(
            job=job, applicant=request.user
        )
        return redirect ('booking',pk=pk)
    return redirect('job_details',pk=pk)

# Step 1: click Apply. This saves the Application, then opens the Booking page.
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
        return redirect('booking', pk=application.pk)

    return redirect('job-details', pk=pk)


# Step 2: the Booking page. The customer gives (or updates) the location here.
@login_required
def booking(request, p):

    # only the person who applied can open their own booking
    app = get_object_or_404(Application, pk=p, applicant=request.user)

    # the saved address, or None if this is the first visit
    address = DeliveryAddress.objects.filter(application=app).first()

    if request.method == 'POST':
        form = DeliveryAddressForm(request.POST, instance=address)
        if form.is_valid():
            address = form.save(commit=False)     # build it, do not save yet
            address.application = app    # connect it to the application
            address.save()
            messages.success(request, 'Booking saved.')
            return redirect('my-applications')
    else:
        form = DeliveryAddressForm(instance=address)

    return render(request, 'jobs/booking.html', {
        'form': form,
        'job': app.job,
        'application': app,
    })


# The jobs I applied to
class MyApplicationsView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/booking.html'
    context_object_name = 'my_applications'

    def get_queryset(self):
        return (
            Application.objects
            .filter(applicant=self.request.user)
            .select_related('job', 'address')
            .order_by('-date_applied')
        )


# People who applied to ONE of my jobs (only the job's owner can open it)
class JobApplicantsView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/booking.html.html'
    context_object_name = 'applications'

    def get_queryset(self):
        # 404 if the job does not exist or belongs to somebody else
        self.job = get_object_or_404(
            Job, pk=self.kwargs['pk'], posted_by=self.request.user
        )
        return (
            Application.objects
            .filter(job=self.job)
            .select_related('applicant', 'address')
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