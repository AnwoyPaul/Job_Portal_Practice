from django.urls import path

from . import views

app_name = 'panel'

urlpatterns = [
    path('', views.DashboardView.as_view(), name='dashboard'),

    path('users/', views.UserListView.as_view(), name='user_list'),
    path('users/new/', views.UserCreateView.as_view(), name='user_create'),
    path('users/<int:pk>/', views.UserDetailView.as_view(), name='user_detail'),
    path('users/<int:pk>/edit/', views.UserUpdateView.as_view(), name='user_edit'),
    path('users/<int:pk>/password/', views.UserPasswordView.as_view(), name='user_password'),
    path('users/<int:pk>/delete/', views.UserDeleteView.as_view(), name='user_delete'),
    path('users/<int:pk>/status/', views.UserStatusView.as_view(), name='user_status'),

    path('services/', views.ServiceListView.as_view(), name='service_list'),
    path('services/<int:pk>/', views.ServiceDetailView.as_view(), name='service_detail'),
    path('services/<int:pk>/review/', views.ServiceReviewView.as_view(), name='service_review'),
    path('services/<int:pk>/edit/', views.ServiceUpdateView.as_view(), name='service_edit'),
    path('services/<int:pk>/delete/', views.ServiceDeleteView.as_view(), name='service_delete'),

    path('categories/', views.CategoryListView.as_view(), name='category_list'),
    path('categories/new/', views.CategoryCreateView.as_view(), name='category_create'),
    path('categories/<int:pk>/edit/', views.CategoryUpdateView.as_view(), name='category_edit'),
    path('categories/<int:pk>/delete/', views.CategoryDeleteView.as_view(), name='category_delete'),

    path('bookings/', views.BookingListView.as_view(), name='booking_list'),
    path('bookings/<int:pk>/status/', views.BookingStatusView.as_view(), name='booking_status'),
    path('bookings/<int:pk>/delete/', views.BookingDeleteView.as_view(), name='booking_delete'),

    path('payments/', views.PaymentListView.as_view(), name='payment_list'),

    path('addresses/', views.AddressListView.as_view(), name='address_list'),
    path('addresses/<int:pk>/', views.AddressDetailView.as_view(), name='address_detail'),

    path('documents/', views.DocumentListView.as_view(), name='document_list'),
    path('documents/<int:pk>/', views.DocumentDetailView.as_view(), name='document_detail'),

    path('skills/', views.SkillDocumentListView.as_view(), name='skill_list'),
    path('skills/<int:pk>/', views.SkillDocumentDetailView.as_view(), name='skill_detail'),
    path('skills/<int:pk>/review/', views.SkillDocumentReviewView.as_view(), name='skill_review'),

    path('profiles/', views.ProfileListView.as_view(), name='profile_list'),

    path('notifications/', views.NotificationListView.as_view(), name='notification_list'),
    path('notifications/<int:pk>/delete/', views.NotificationDeleteView.as_view(), name='notification_delete'),

    path('support/', views.SupportListView.as_view(), name='support_list'),
    path('support/<int:pk>/', views.SupportChatView.as_view(), name='support_chat'),

    path('activity/', views.ActivityLogView.as_view(), name='activity_list'),
]
