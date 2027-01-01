"""The worker's own details, public profile and dashboard."""
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import DetailView, TemplateView, UpdateView

from ..forms import UserInfoForm
from ..models import BookingReview, Job, Payment, Userinfo
from .common import APPROVED_SKILLS, approved_documents, can_see_worker, unread_chats, worker_desk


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
        messages.success(self.request, 'Profile saved.')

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
            .with_rating()
            .prefetch_related('categories', APPROVED_SKILLS)
        )
        # what customers said about ALL the services of this worker
        reviews = BookingReview.objects.filter(application__job__posted_by=self.object)
        context['reviews'] = reviews.select_related('application__applicant', 'application__job')[:20]
        context['rating'] = reviews.aggregate(average=Avg('rating'), total=Count('id'))
        return context


class WorkerDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'jobs/worker_dashboard.html'

    def test_func(self):
        return self.request.user.role == 'worker'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(worker_desk(self.request.user))
        lists = {key: rows for _, key, _, rows in context['groups']}
        booked, dues = lists['booked'], lists['due']
        context['money'] = {
            'received': sum(a.paid_total for a in lists['booked'] + lists['completed']),
            'due': sum(a.due_now for a in dues),
            # agreed money that comes later: the rest of the jobs that are not finished
            'later': sum(a.balance - a.due_now for a in booked),
        }
        context['next_jobs'] = booked[:5]
        context['time_asks'] = [a for a in booked if a.new_time_by == 'customer']
        context['new_chats'] = unread_chats(self.request.user)
        context['history'] = (Payment.objects
                              .filter(application__job__posted_by=self.request.user, status='paid')
                              .select_related('application__job', 'application__applicant')
                              .order_by('-paid_at', '-id')[:30])
        reviews = BookingReview.objects.filter(application__job__posted_by=self.request.user)
        context['rating'] = reviews.aggregate(average=Avg('rating'), total=Count('id'))
        return context
