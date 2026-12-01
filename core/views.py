from django.views.generic import TemplateView
from accounts.models import Profile


class HomeView(TemplateView):

    template_name = 'core/home.html'

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        user = self.request.user

        if user.is_authenticated and user.role == 'customer':

            try:
                context['profile'] = user.profile

            except Profile.DoesNotExist:
                context['profile'] = None

        return context