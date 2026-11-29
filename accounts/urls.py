from django.urls import path
from django.contrib.auth.views import LogoutView
from .views import signup, AccountLoginView
from .views import UserListView

from . import views


urlpatterns = [
    path('signup/',  views.signup, name='signup'),

    path('login/', AccountLoginView.as_view(), name='login'),

    path('logout/', LogoutView.as_view(), name='logout'),

    path('user/', UserListView.as_view(), name='users'),
]