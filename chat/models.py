from django.conf import settings
from django.db import models


class ChatMessage(models.Model):
    """One message. It belongs to ONE of two kinds of chat:
      booking chat  -> "booking" is filled: the customer and the worker of that booking
      support chat  -> "member" is filled: that customer or worker, and our staff"""

    MAX_LENGTH = 1000

    booking = models.ForeignKey('jobs.Application', on_delete=models.CASCADE, null=True, blank=True,
                                related_name='chat_messages')
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
                               related_name='support_messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                               related_name='sent_messages')
    text = models.TextField(max_length=MAX_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [
            # exactly one of the two is filled
            models.CheckConstraint(
                condition=models.Q(booking__isnull=False, member__isnull=True)
                | models.Q(booking__isnull=True, member__isnull=False),
                name='chat_booking_or_member',
            ),
        ]

    def __str__(self):
        return f'{self.sender}: {self.text[:30]}'
