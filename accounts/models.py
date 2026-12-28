from django.db import models
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from core.models import TimeStampedModel
from django.templatetags.static import static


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
  @property
  def avatar_url(self):
    # 1) picture from "My Profile"  2) picture from the worker form  3) default picture
    profile = getattr(self, 'profile', None)
    if profile and profile.avatar:
      return profile.avatar.url
    userdata = getattr(self, 'userdata', None)
    if userdata and userdata.profile_picture:
      return userdata.profile_picture.url
    return static('assets/img/default-avatar.svg')
  @property
  def is_verified(self):
    # True only for a worker whose documents a Skill Reviewer approved
    userdata = getattr(self, 'userdata', None)
    return bool(userdata and userdata.status == 'approved')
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

  