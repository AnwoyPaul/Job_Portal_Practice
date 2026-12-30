from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import DetailView, ListView, UpdateView

from jobs.models import Application, DeliveryAddress, Userinfo
 
from .forms import AccountLoginForm, ProfileForm, SignupForm
from .models import CustomUser, Profile


def signup(request):
    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Account created. Please log in.')
            return redirect('login')
    else:
        form = SignupForm()

    return render(request, 'accounts/signup.html', {'form': form})


class AccountLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = AccountLoginForm      # shows the suspension message


class UserListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = CustomUser
    template_name = 'accounts/users.html'
    context_object_name = 'users'

    def test_func(self):
        return self.request.user.is_superuser or self.request.user.role == 'admin'


class ProfileView(LoginRequiredMixin, DetailView):
    model = Profile
    template_name = 'accounts/profile_view.html'
    context_object_name = 'profileview'

    def get_object(self, queryset=None):
        profile = Profile.objects.filter(user=self.request.user).first()
        if profile is None:
            return Profile(user=self.request.user)   # empty, not saved
        return profile

    def get_context_data(self, **kwargs):
        # everything about this account on ONE page
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['info'] = Userinfo.objects.filter(users=user).first()
        context['address'] = DeliveryAddress.objects.filter(user=user).first()
        mine = (Application.objects.filter(job__posted_by=user) if user.role == 'worker'
                else Application.objects.filter(applicant=user))
        context['counts'] = {s: mine.filter(status=s).count() for s in ('pending', 'booked', 'completed')}
        return context
 

class ProfileSetupView(LoginRequiredMixin, UpdateView):
    model = Profile
    form_class = ProfileForm
    template_name = 'accounts/profile_setup.html'
    context_object_name = 'profilesetup'
    success_url = reverse_lazy('profileV')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user      # ProfileForm needs the role
        return kwargs
    

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.user.role == 'worker':
            context['location_title'] = 'Your work location'
            context['location_help'] = (
                'Place the pin where you work from. '
                'Customers near this place will find you.'
            )
        else:
            context['location_title'] = 'Your home location'
            context['location_help'] = (
                'Place the pin on your home. '
                'We use it to show workers near you.'
            )
        return context

    def get_object(self, queryset=None):
        profile = Profile.objects.filter(user=self.request.user).first()
        if profile is None:
            return Profile(user=self.request.user)
        return profile

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, 'Profile saved.')
        return super().form_valid(form)


@login_required
def dashboard_redirect(request):
    """After login every role goes to the home page for now.
    Later: worker -> worker dashboard (Day 2)."""
    if request.user.is_staff:
        return redirect('panel:dashboard')
    return redirect('home')
