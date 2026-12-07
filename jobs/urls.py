from django.urls import path

from .views import (
    JobDetailsView,
    JobListView,
    MyProfileView,
    ProfileView,
    JobCreateView,
    JobUpdateView,
    workerJobview,
    JobDeleteView,
    apply_for_job,
    MyApplicationsView,
    JobApplicantsView,
)

urlpatterns = [

    path('', JobListView.as_view(), name='job-list'),

    path('post/', JobCreateView.as_view(), name='job-create'),

    path('<int:pk>/', JobDetailsView.as_view(), name='job-details'),

    path('<int:pk>/edit/', JobUpdateView.as_view(), name='job-update'),

    path('profileform/', MyProfileView.as_view(), name='my-profile'),

    path('profile/', ProfileView.as_view(), name='profile'),
    path('myjob/',workerJobview.as_view(),name='myjobs'),
    path('<int:pk>/jobdelete/', JobDeleteView.as_view(), name='job-delete'), 
    
    path('<int:pk>/apply/', apply_for_job, name='job-apply'),
    path('<int:pk>/applicants/', JobApplicantsView.as_view(), name='job-applicants'),
    path('applied/', MyApplicationsView.as_view(), name='my-applications'),

]