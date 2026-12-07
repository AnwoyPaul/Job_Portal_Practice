
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, get_object_or_404
from django.urls import reverse_lazy
from django.contrib import messages
from django.views.generic import DetailView, ListView, UpdateView, CreateView,DeleteView
from .forms import UserInfoForm, JobForm

from .models import Userinfo, Application, Job,usersadd

from .forms import UserInfoForm,usersaddForm


# Show available jobs
class JobListView(ListView):

    model = Job
    template_name = 'jobs/job_list.html'
    context_object_name = 'all_jobs'


# Show individual job details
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

# Worker applies for a job
# Worker applies for a job (the Apply button sends a POST here)
@login_required
def apply_for_job(request, pk):

    job = get_object_or_404(Job, pk=pk)

    if request.method != 'POST':
        return redirect('job-details', pk=pk)

    if job.posted_by == request.user:
        messages.error(request, 'You cannot apply to your own job.')

    else:
        # get_or_create: finds the row if it exists, makes it if it does not
        application, created = Application.objects.get_or_create(
            job=job,
            applicant=request.user,
        )
        if created:
            return redirect ('applicant_Info')
            
        else:
            messages.info(request, 'You already applied to this job.')

    return redirect('job-details', pk=pk)


# The jobs I applied to
class MyApplicationsView(LoginRequiredMixin, ListView):

    model = Application
    template_name = 'jobs/my_applications.html'
    context_object_name = 'my_applications'

    def get_queryset(self):
        return (
            Application.objects
            .filter(applicant=self.request.user)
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
            .select_related('applicant')
            .order_by('-date_applied')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['job'] = self.job
        return context


class workerJobview(LoginRequiredMixin,ListView):
    model=Job
    template_name= 'jobs/my_jobs.html'
    context_object_name='my_jobs'
    def get_queryset(self):
        return Job.objects.filter(posted_by= self.request.user)

class JobDeleteView(LoginRequiredMixin,DeleteView):
    model=Job
    template_name='jobs/job_delete.html'
    success_url = reverse_lazy('myjobs')

    def get_queryset(self):
        return Job.objects.filter(posted_by=self.request.user)
    
class usersaddView(LoginRequiredMixin,UpdateView):
    model= usersadd
    form_class=usersaddForm
    template_name='jobs/applicant_info.html'
    context_object_name = 'useradd'
    success_url = reverse_lazy('my-applications')

    def get_form_kwargs(self):
            kwargs = super().get_form_kwargs()
            kwargs['user'] = self.request.user      # ProfileForm needs the role
            return kwargs
    def get_object(self, queryset=None):
            profile = usersadd.objects.filter(user=self.request.user).first()
            if profile is None:
                return usersadd(user=self.request.user)
            return profile
    
    def form_valid(self, form):
            form.instance.user = self.request.user
            messages.success(self.request, 'Address saved.')
            return super().form_valid(form)

    

