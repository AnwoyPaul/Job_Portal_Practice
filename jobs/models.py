from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models



private_uploads = FileSystemStorage(
    location=settings.BASE_DIR / 'private_uploads',
)

def private_storage():
    # a function, so the migration does not store a folder of YOUR computer
    return private_uploads


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)   # used in the URL: ?category=plumbing
    is_active = models.BooleanField(default=True)         # untick to hide it without deleting

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name

class JobQuerySet(models.QuerySet):

    def visible(self):
        """The services customers may see and book: the worker is active, the service
        has a category, and the worker has an approved skill document for EVERY one of them."""
        links = Job.categories.through.objects.filter(job_id=models.OuterRef('pk'))
        proof = SkillDocument.objects.filter(
            status='approved',
            worker_id=models.OuterRef(models.OuterRef('posted_by_id')),
            category_id=models.OuterRef('category_id'),
        )
        return self.filter(
            models.Exists(links),
            ~models.Exists(links.filter(~models.Exists(proof))),
            review_status='approved',
            status='open',                  # pending, booked and done are not listed
            posted_by__is_active=True,
        )


class Job(models.Model):
    objects = JobQuerySet.as_manager()

    title = models.CharField(max_length=200)
        # one job can be in several categories (fan repair = Home + Mechanical)
    categories = models.ManyToManyField(
        Category,
        related_name='jobs',
        blank=True,
    )
    c_name = models.CharField(max_length=200, blank=True, default='Self')
    description = models.TextField()
    # the picture customers see on the card, the detail page and the cart (optional)
    image = models.ImageField(upload_to='service_pictures/', blank=True)
    location = models.CharField(max_length=100)
    salary = models.DecimalField(max_digits=10, decimal_places=2)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='posted_jobs',
    )
    date_posted = models.DateField(auto_now_add=True)
    # does the service really match its categories? A reviewer decides.
    REVIEW_CHOICES = [
        ('pending', 'Waiting for review'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]
    # default "approved": services that already exist stay as they are
    review_status = models.CharField(max_length=10, choices=REVIEW_CHOICES, default='approved')
    review_reason = models.CharField(max_length=300, blank=True)

    STATUS_CHOICES = [
        ('open', 'Open'),
        ('pending', 'Pending'),
        ('booked', 'Booked'),
        ('done', 'Done'),                # finished, the worker can repost it
    ]
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='open')
 
    def sync_status(self):
        """Set the status from the bookings. "done" stays until the worker reposts."""
        found = set(self.application_set_statuses())
        if 'booked' in found:
            new = 'booked'
        elif 'pending' in found:
            new = 'pending'
        else:
            new = 'open' if self.status in ('pending', 'booked') else self.status
        if new != self.status:
            self.status = new
            self.save(update_fields=['status'])
 
    def application_set_statuses(self):
        return Application.objects.filter(job=self).values_list('status', flat=True)
 
    class Meta:
        ordering = ['-date_posted']

    def __str__(self):
        return self.title

    @property
    def is_verified(self):
        # the badge is per KIND OF WORK: every category of this service must be proved
        needed = {category.pk for category in self.categories.all()}
        return bool(needed) and needed <= self.posted_by.verified_category_ids


class PriceOption(models.Model):
    """One choice of a service, e.g. "1200 sq ft" for 200 or "1500 sq ft" for 300."""

    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name='options',
    )
    label = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ['price', 'id']          # cheapest first

    def __str__(self):
        return f'{self.label}: {self.price}'


class Application(models.Model):
    job = models.ForeignKey(Job, on_delete=models.CASCADE)
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='job_applications',
    )
    date_applied = models.DateField(auto_now_add=True)
    STATUS_CHOICES = [
        ('cart', 'In cart'),
        ('pending', 'Pending'),          # asked, the worker has not answered
        ('booked', 'Booked'),
        ('completed', 'Completed'),
        ('cancelled', 'Declined or cancelled'),
    ]
    ACTIVE = ('cart', 'pending', 'booked')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='cart')
    scheduled_for = models.DateTimeField(null=True, blank=True)   # when the customer needs it
    # what the customer chose, copied at the time of booking, so a later change
    # of the worker's prices never changes an old booking
    option_label = models.CharField(max_length=100, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['job', 'applicant'],
                # finished or cancelled rows stay as history, so the same job can be booked again
                condition=models.Q(status__in=['cart', 'pending', 'booked']),
                name='unique_active_application',
            ),
        ]

    def __str__(self):
        return f'{self.applicant} applied to {self.job}'

    @property
    def amount(self):
        # old rows have no copied price: they use the service price, as before
        return self.price if self.price is not None else self.job.salary



from django.db import models
from django.conf import settings


class Userinfo(models.Model):

    users = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='userdata'
    )

    firstn = models.CharField(max_length=60)

    lastn = models.CharField(max_length=60, blank=True)

    age = models.IntegerField(null=True, blank=True)

    add = models.TextField(max_length=150)

    profile_picture = models.ImageField(
        upload_to='profile_pictures/',
        blank=True
    )

    nid_document = models.FileField(
        upload_to='nid_documents/',
        storage=private_storage,       # no public address, only our file view serves it
    )

    def __str__(self):
        return self.users.username


class SkillDocument(models.Model):
    """One proof of a skill: a certificate, a training paper, a licence.
    A worker can upload many. A Skill Reviewer approves or rejects each one."""

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='skill_documents'
    )

    title = models.CharField(max_length=120)

    # which kind of work this proves (optional)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='skill_documents'
    )

    details = models.TextField(max_length=300, blank=True)

    # saved in the PRIVATE folder: it has no public address, only our file view serves it
    document = models.FileField(
        upload_to='skill_documents/',
        storage=private_storage
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='pending'
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_skill_documents'
    )

    reviewed_at = models.DateTimeField(null=True, blank=True)

    reject_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']
        # one extra permission: only people who hold it may approve / reject
        permissions = [
            ('review_skilldocument', 'Can approve or reject skill documents'),
        ]

    def __str__(self):
        return f'{self.worker} - {self.title}'

class DeliveryAddress(models.Model):
    """Where the service must be done. One address for each application."""

    
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='address',
    )
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=14)
    building = models.CharField(max_length=120)
    colony = models.CharField(max_length=150)
    region = models.CharField(max_length=50)
    city = models.CharField(max_length=50)
    area = models.CharField(max_length=120)
    address = models.TextField(max_length=350)
    # map pin is optional: the user may not know the exact spot
    d_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    d_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    def __str__(self):
        return f"Address of {self.user}"    



        