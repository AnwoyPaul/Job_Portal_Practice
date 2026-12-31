from django.urls import path

from .views import booking_chat, support_chat

urlpatterns = [
    path('booking/<int:pk>/', booking_chat, name='booking-chat'),
    path('support/', support_chat, name='support-chat'),
]
