
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, get_object_or_404
from django.urls import reverse_lazy
from django.contrib import messages
from django.views.generic import DetailView, ListView, UpdateView, CreateView,DeleteView
from .forms import UserInfoForm, JobForm

from .models import Userinfo, Application, Job
from .forms import UserInfoForm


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
@login_required
def apply_for_job(request, pk):

    if request.method == 'POST':

        if request.user.role != 'worker':
            return redirect('job-list')

        job = get_object_or_404(Job, pk=pk)

        Application.objects.get_or_create(
            job=job,
            applicant=request.user
        )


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
    

    

