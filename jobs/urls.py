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
    CartView,
    address_edit,
    JobApplicantsView,
    booking,
    remove_from_cart,
    SkillCreateView,
    SkillDeleteView,
    SkillListView,
    SkillUpdateView,
    skill_file,
    nid_file,
    WorkerProfileView,
)

urlpatterns = [
    path('', JobListView.as_view(), name='job-list'),
    path('post/', JobCreateView.as_view(), name='job-create'),
    path('<int:pk>/', JobDetailsView.as_view(), name='job-details'),
    path('<int:pk>/edit/', JobUpdateView.as_view(), name='job-update'),
    path('profileform/', MyProfileView.as_view(), name='my-profile'),
    path('profile/', ProfileView.as_view(), name='profile'),
    path('myjob/', workerJobview.as_view(), name='myjobs'),
    path('<int:pk>/jobdelete/', JobDeleteView.as_view(), name='job-delete'),

    path('<int:pk>/apply/', apply_for_job, name='job-apply'),
    path('<int:pk>/applicants/', JobApplicantsView.as_view(), name='job-applicants'),
    path('cart/', CartView.as_view(), name='cart'),
    path('applied/', MyApplicationsView.as_view(), name='my-applications'),
    path('booking/<int:pk>/', booking, name='booking'),
    path('booking/<int:pk>/address/', address_edit, name='address-edit'),
    path('cart/<int:pk>/remove/', remove_from_cart, name='cart-remove'),

    path('skills/', SkillListView.as_view(), name='skill-list'),
    path('skills/add/', SkillCreateView.as_view(), name='skill-add'),
    path('skills/<int:pk>/edit/', SkillUpdateView.as_view(), name='skill-edit'),
    path('skills/<int:pk>/delete/', SkillDeleteView.as_view(), name='skill-delete'),
    path('skills/<int:pk>/file/', skill_file, name='skill-file'),
 
    path('nid/<int:pk>/file/', nid_file, name='nid-file'),
    path('workers/<int:pk>/', WorkerProfileView.as_view(), name='worker-profile'),
]
