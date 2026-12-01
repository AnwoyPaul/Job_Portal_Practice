from django.urls import path
from django.contrib.auth.views import LogoutView

from . import views
from .views import (
    AccountLoginView,
    UserListView,
    ProfileView,
    ProfileSetupView
)


urlpatterns = [

    path('signup/', views.signup, name='signup'),

    path('login/', AccountLoginView.as_view(), name='login'),

    path('logout/', LogoutView.as_view(), name='logout'),

    path('user/', UserListView.as_view(), name='users'),

    path('profileview/', ProfileView.as_view(), name='profileV'),

    path('profilesetup/', ProfileSetupView.as_view(), name='profileS'),

    path(
        'dashboard/',
        views.dashboard_redirect,
        name='dashboard'
    ),

]