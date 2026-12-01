from django.contrib.auth.views import LoginView
from django.contrib.auth.decorators import login_required

from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views.generic import DetailView, ListView ,UpdateView,RedirectView
from django.urls import reverse_lazy
from .forms import SignupForm,ProfileForm
from .models import CustomUser,Profile
from django.contrib.auth.mixins import UserPassesTestMixin


def signup(request):
    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('login')
    else:
        form = SignupForm()

    return render(request, 'accounts/signup.html', {'form': form})


class AccountLoginView(LoginView):
    template_name = 'accounts/login.html'


class UserListView(
    LoginRequiredMixin,
    UserPassesTestMixin,
    ListView
):

    model = CustomUser
    template_name = 'accounts/users.html'
    context_object_name = 'users'

    def test_func(self):

        return (
            self.request.user.is_superuser
            or self.request.user.role == 'admin'
        )

class ProfileView(LoginRequiredMixin,DetailView):
    model= Profile
    template_name= 'accounts/profile_view.html'
    context_object_name='profileview'
    

    def get_object(self, queryset=None):

        profile = Profile.objects.filter(
            user=self.request.user
        ).first()

        if profile is None:
            return Profile(user=self.request.user)

        return profile
class ProfileSetupView(LoginRequiredMixin, UpdateView):

    model = Profile
    form_class = ProfileForm

    template_name = 'accounts/profile_setup.html'
    context_object_name = 'profilesetup'

    success_url = reverse_lazy('profileV')

    def get_object(self, queryset=None):

        profile = Profile.objects.filter(
            user=self.request.user
        ).first()

        if profile is None:
            return Profile(user=self.request.user)

        return profile

    def form_valid(self, form):

        form.instance.user = self.request.user

        return super().form_valid(form)

@login_required
def dashboard_redirect(request):

    user = request.user

    if user.role == 'customer':
        return redirect('home')

    elif user.role == 'worker':
        return redirect('profile')

    return redirect('home')





