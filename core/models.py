from django.db import models
from django.conf import settings

class TimeStampedModel(models.Model):
  created_at = models.DateTimeField(auto_now_add=True)

  updated_at = models.DateTimeField(auto_now=True)

  class Meta:
     abstract = True




class Notification(TimeStampedModel):# it inherit property from "TimeStampedModel" model
  type_Choices= [
    ('offer', 'Offer'),
      ('booking', 'Booking'),
      ('review', 'Review'),
      ('payment', 'Payment'),
      ('verification', 'Verification'),
      ('chat', 'Message'),
  ]
  
  
  user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
  type = models.CharField(
    max_length= 30,
    choices= type_Choices
  )
  message = models.TextField()
  link = models.TextField(blank=True)
  read_at = models.DateTimeField(null=True , blank=True)

  @classmethod
  def send(cls, user, kind, message, link=''):
    # The ONE way to tell a user something, from any view:
    #   Notification.send(worker, 'booking', 'New booking ...', reverse('myjobs'))
    return cls.objects.create(user=user, type=kind, message=message, link=link)

  def __str__(self):
    return f"{self.user} - {self.type}"

class AuditLog(TimeStampedModel):
  actor=models.ForeignKey(settings.AUTH_USER_MODEL,
    
    on_delete=models.SET_NULL,
    blank=True,
    null=True 
    )
  action= models.TextField(
    max_length=60,

  )
  entity = models.TextField(max_length=60)
  entity_id = models.PositiveBigIntegerField()
  details =models.TextField(blank=True)
  def __str__(self):
    return f"{self.actor} - {self.action}"
  
  