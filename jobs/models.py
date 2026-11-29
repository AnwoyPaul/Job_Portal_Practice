from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models


private_uploads = FileSystemStorage(
    location=settings.BASE_DIR / 'private_uploads',
)


class Job(models.Model):
    title = models.CharField(max_length=200)
    c_name = models.CharField(max_length=200)
    description = models.TextField()
    location = models.CharField(max_length=100)
    salary = models.DecimalField(max_digits=10, decimal_places=2)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='posted_jobs',
    )
    date_posted = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ['-date_posted']

    def __str__(self):
        return self.title


class Application(models.Model):
    job = models.ForeignKey(Job, on_delete=models.CASCADE)
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='job_applications',
    )
    date_applied = models.DateField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['job', 'applicant'],
                name='unique_job_application',
            ),
        ]

    def __str__(self):
        return f'{self.applicant} applied to {self.job}'


class Userinfo(models.Model):
    users = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='userdata',
    )
    firstn = models.CharField(max_length=60)
    lastn = models.CharField(max_length=60, blank=True)
    age = models.IntegerField(null=True)
    add = models.TextField(max_length=150)

    profile_picture = models.ImageField(
        upload_to='profile_pictures/',
        blank=True,
    )
    nid_document = models.FileField(
        storage=private_uploads,
        upload_to='nid_documents/',
        blank=True,
    )

    @property
    def full_name(self):
        return f'{self.firstn} {self.lastn}'.strip()

    def __str__(self):
        return self.full_name