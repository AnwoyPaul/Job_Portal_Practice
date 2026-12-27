from django.views.generic import TemplateView
from accounts.models import Profile
from jobs.models import Job


class HomeView(TemplateView):

    template_name = 'core/home.html'

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        user = self.request.user

        # newest services, shown on the home page
        context['latest_jobs'] = Job.objects.select_related('posted_by').prefetch_related('categories')[:6]

        if user.is_authenticated:
            try:
                context['profile'] = user.profile
            except Profile.DoesNotExist:
                context['profile'] = None

        return context
    