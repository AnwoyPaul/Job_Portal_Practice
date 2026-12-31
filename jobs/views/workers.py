"""The worker's own details, public profile and dashboard."""
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import DetailView, TemplateView, UpdateView

from ..forms import UserInfoForm
from ..models import Application, BookingReview, Job, Payment, Userinfo
from .common import APPROVED_SKILLS, approved_documents, can_see_worker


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
