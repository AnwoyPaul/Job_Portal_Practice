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
    # True when a Skill Reviewer approved at least ONE of the worker's skill documents.
    # The browse and home pages load the approved ones for all cards at once
    # (see Prefetch in the views) and put them in approved_skills: no query per card.
    approved = getattr(self, 'approved_skills', None)
    if approved is not None:
      return bool(approved)
    return self.skill_documents.filter(status='approved').exists()
  @property
  def verified_category_ids(self):
    # the kinds of work this worker may post: one approved document is needed for each
    approved = getattr(self, 'approved_skills', None)
    if approved is None:
      approved = self.skill_documents.filter(status='approved')
    return {skill.category_id for skill in approved if skill.category_id}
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
  # about the person
  bio=models.TextField(max_length=500,blank=True)
  languages=models.CharField(max_length=120,blank=True)
  # workers only
  DAYS=[('sat','Saturday'),('sun','Sunday'),('mon','Monday'),('tue','Tuesday'),
        ('wed','Wednesday'),('thu','Thursday'),('fri','Friday')]
  experience_years=models.PositiveSmallIntegerField(null=True,blank=True)
  work_days=models.CharField(max_length=30,blank=True)     # "sat,sun,mon"
  work_from=models.TimeField(null=True,blank=True)
  work_to=models.TimeField(null=True,blank=True)
 
  @property
  def day_keys(self):
    return [d for d in self.work_days.split(',') if d]
 
  @property
  def work_days_text(self):
    names=dict(self.DAYS)
    return ', '.join(names[d] for d in self.day_keys if d in names)
 
  def __str__(self):
    return f"{self.user.username}'s Profile"



  