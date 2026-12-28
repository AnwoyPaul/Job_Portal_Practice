from django.urls import path
from .views import HomeView, NotificationListView, notification_open, notifications_read_all

urlpatterns = [
    path('', HomeView.as_view(), name='home'),

    path('notifications/', NotificationListView.as_view(), name='notifications'),
    path('notifications/read-all/', notifications_read_all, name='notifications-read-all'),
    path('notifications/<int:pk>/open/', notification_open, name='notification-open'),
]
