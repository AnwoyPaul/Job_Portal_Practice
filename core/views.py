from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import ListView, TemplateView
from accounts.models import Profile
from core.models import Notification
from jobs.models import Job
from jobs.views import APPROVED_SKILLS


class HomeView(TemplateView):

    template_name = 'core/home.html'

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        user = self.request.user

        # newest services, shown on the home page
        context['latest_jobs'] = Job.objects.filter(posted_by__is_active=True).select_related('posted_by').prefetch_related('categories', APPROVED_SKILLS)[:6]

        if user.is_authenticated:
            try:
                context['profile'] = user.profile
            except Profile.DoesNotExist:
                context['profile'] = None

        return context
    

# ------------------------------------------------------------ notifications (the bell)
# The notifications of the logged-in user, newest first.
class NotificationListView(LoginRequiredMixin, ListView):

    template_name = 'core/notifications.html'
    context_object_name = 'notifications'
    paginate_by = 15

    def get_queryset(self):
        # only MY rows: nobody can read somebody else's notifications
        return Notification.objects.filter(user=self.request.user).order_by('-id')


# Click on one notification: mark it as read, then go to the page it talks about.
@login_required
def notification_open(request, pk):

    # a notification that is not mine gives 404
    note = get_object_or_404(Notification, pk=pk, user=request.user)

    if note.read_at is None:
        note.read_at = timezone.now()
        note.save(update_fields=['read_at'])

    # go to note.link, but only if it is a page of OUR site
    if note.link and url_has_allowed_host_and_scheme(note.link, allowed_hosts={request.get_host()}):
        return redirect(note.link)

    return redirect('notifications')


# "Mark all as read" button (POST only).
@login_required
@require_POST
def notifications_read_all(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return redirect('notifications')
