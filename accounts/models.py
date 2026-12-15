from django.db import models
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from core.models import TimeStampedModel

class CustomUser(AbstractUser):
  ROLE_CHOICES = [
    ('customer', 'Customer'),
    ('worker', 'Worker'),
    ('reviewer', 'Reviewer'),
    ('admin', 'Admin'),
    ('staff','Staff'),
  ]
  suspension_reason= models.TextField(blank=True)

  role= models.CharField(max_length=20,choices=ROLE_CHOICES,default='customer')
  def __str__ (self):
    return self.username

class Profile(TimeStampedModel):
  user =models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='profile')
  phone=models.CharField(max_length=20,blank=True)
  avatar=models.ImageField(
    upload_to='profile_pictures/',
    blank=True
  )
  lat =models.DecimalField(
    max_digits=9,
    decimal_places=6,
    null=True,
    blank=True
  )
  lng =models.DecimalField(
    max_digits=9,
    decimal_places=6,
    null=True,
    blank=True
  )
  
  area_text =models.CharField(
    max_length=120,
    blank=True
  )
  def __str__(self):
    return f"{self.user.username}'s Profile"
  

