from django.urls import path

from .views import JobDetailsView, JobListView, MyProfileView, ProfileView



urlpatterns = [
    path('', JobListView.as_view(), name='job-list'),
    path('jobs/<int:pk>/', JobDetailsView.as_view(), name='job-details'),
    path('profileform/', MyProfileView.as_view(), name='my-profile'),
    path('profile/', ProfileView.as_view(), name='profile'),
    ]