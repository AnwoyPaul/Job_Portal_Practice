from django.contrib.auth.views import LoginView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views.generic import DetailView, ListView

from .forms import CustomCreationFrom
from .models import CustomUser


def signup(request):
    if request.method == 'POST':
        form = CustomCreationFrom(request.POST)
        if form.is_valid():
            form.save()
            return redirect('login')
    else:
        form = CustomCreationFrom()

    return render(request, 'accounts/signup.html', {'form': form})


class AccountLoginView(LoginView):
    template_name = 'accounts/login.html'


class UserListView(LoginRequiredMixin,ListView):
    model = CustomUser
    template_name = 'accounts/users.html'
    context_object_name = 'users'


