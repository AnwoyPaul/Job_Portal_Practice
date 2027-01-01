from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.db.models.functions import Coalesce
from django.utils import timezone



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

    def public(self):
        """The services customers may SEE: the worker is active, the service has a category,
        a reviewer approved it, and the worker has an approved skill document for EVERY category.
        Open, assigned and completed services are all public (the list shows a status for each)."""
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
            posted_by__is_active=True,
        )

    def visible(self):
        """The services a customer may BOOK right now: public AND still open."""
        return self.public().filter(status='open')

    def with_rating(self):
        """Adds the numbers of the service card: stars (or None), review_total and done_total.
        Small sub-queries, not joins, so a service with two categories is not counted twice."""
        reviews = (BookingReview.objects.filter(application__job=models.OuterRef('pk'))
                   .order_by().values('application__job'))
        done = (Application.objects.filter(job=models.OuterRef('pk'), status='completed')
                .order_by().values('job'))
        return self.annotate(
            stars=models.Subquery(reviews.annotate(n=models.Avg('rating')).values('n')),
            review_total=Coalesce(models.Subquery(reviews.annotate(n=models.Count('pk')).values('n')), 0),
            done_total=Coalesce(models.Subquery(done.annotate(n=models.Count('pk')).values('n')), 0),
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

    @property
    def status_key(self):
        # what customers see: open / assigned (waiting for the worker) / closed (accepted or finished)
        return {'open': 'open', 'pending': 'assigned', 'booked': 'closed', 'done': 'closed'}[self.status]

    @property
    def status_label(self):
        return self.status_key.capitalize()

    class Meta:
        ordering = ['-date_posted']

    def __str__(self):
        return self.title

    @property
    def is_verified(self):
        # the badge is per KIND OF WORK: every category of this service must be proved
        needed = {category.pk for category in self.categories.all()}
        return bool(needed) and needed <= self.posted_by.verified_category_ids

    @property
    def has_history(self):
        # deleting a service also deletes its bookings, payments and reviews,
        # so a service with a real booking or any payment must be kept
        return Application.objects.filter(
            models.Q(status__in=('pending', 'booked', 'completed')) | models.Q(payments__isnull=False),
            job=self,
        ).exists()

    @property
    def unproved_categories(self):
        # ticked categories WITHOUT an approved document. While there is one, customers cannot see the service.
        proved = self.posted_by.verified_category_ids
        return [category for category in self.categories.all() if category.pk not in proved]

    @property
    def unticked_categories(self):
        # a hint for the reviewer: "plumbing" is written in the text, but Plumbing is not ticked
        text = f'{self.title} {self.description}'.lower()
        ticked = {category.pk for category in self.categories.all()}
        found = []
        for category in Category.objects.filter(is_active=True).exclude(pk__in=ticked):
            word = category.name.split()[0].lower()[:5]      # "Plumbing" -> "plumb", also finds "plumber"
            if len(word) == 5 and word in text:
                found.append(category)
        return found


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
    # the price the customer offered instead of the listed one (the worker accepts it by confirming)
    offer_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # the worker's answer to a pending request: a message, a different price, or both
    counter_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    worker_reply = models.CharField(max_length=300, blank=True)
    # what the customer chose, copied at the time of booking, so a later change
    # of the worker's prices never changes an old booking
    option_label = models.CharField(max_length=100, blank=True)
    # changes to a CONFIRMED booking (jobs/views/changes.py)
    SIDES = [('customer', 'Customer'), ('worker', 'Worker')]
    new_time = models.DateTimeField(null=True, blank=True)        # asked for, waits for the other side
    new_time_by = models.CharField(max_length=10, choices=SIDES, blank=True)
    work_done_at = models.DateTimeField(null=True, blank=True)    # the worker says "finished", the customer must confirm
    cancelled_by = models.CharField(max_length=10, choices=SIDES, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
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

    # ---- the worker says the work is finished, then the customer confirms it.
    # A customer who never answers cannot block the worker: after this many hours the worker may finish alone.
    CONFIRM_HOURS = 48

    @property
    def can_finish_alone(self):
        return bool(self.work_done_at) and timezone.now() >= self.work_done_at + timedelta(hours=self.CONFIRM_HOURS)

    @property
    def asks_customer(self):
        # the customer has a question to answer on the booking page
        return self.status == 'booked' and (bool(self.work_done_at) or self.new_time_by == 'worker')

    # ---- double booking. We do not ask how long a job takes, so every job keeps this many hours free.
    SLOT_HOURS = 2

    @classmethod
    def clashes(cls, worker, when, skip=None):
        """The worker's CONFIRMED bookings (any of their services) that are too close to this time."""
        if when is None:                             # an old booking without a time cannot clash
            return cls.objects.none()
        slot = timedelta(hours=cls.SLOT_HOURS)
        # 10:00 clashes with 08:01 - 11:59; exactly 08:00 or 12:00 is fine
        found = cls.objects.filter(job__posted_by=worker, status='booked',
                                   scheduled_for__gt=when - slot, scheduled_for__lt=when + slot)
        return found.exclude(pk=skip) if skip else found

    # ---- money. The customer pays 20% (advance) after the worker confirms, the rest after the work is done.
    ADVANCE_PERCENT = 20

    @property
    def paid_total(self):
        # .all() (not .filter) so prefetch_related('payments') on a list is used: no extra query per row
        return sum((p.amount for p in self.payments.all() if p.status == 'paid'), Decimal('0'))

    @property
    def advance_due(self):
        return (self.amount * self.ADVANCE_PERCENT / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    @property
    def advance_paid(self):
        return self.paid_total >= self.advance_due

    @property
    def balance(self):
        return max(self.amount - self.paid_total, Decimal('0'))

    @property
    def is_paid(self):
        # fully paid
        return self.balance == 0 and self.paid_total > 0

    # ---- what must the customer pay NOW?
    #   booked    -> the 20% advance (if it is not paid yet)
    #   completed -> everything that is left
    @property
    def due_kind(self):
        if self.status == 'booked' and not self.advance_paid:
            return 'advance'
        if self.status == 'completed' and self.balance > 0:
            return 'final'
        return ''                                    # nothing to pay at this moment

    @property
    def due_now(self):
        if self.due_kind == 'advance':
            return self.advance_due - self.paid_total
        return self.balance if self.due_kind == 'final' else Decimal('0')

    @property
    def cash_waiting(self):
        # the customer said "I pay by cash", the worker has not confirmed it yet
        return any(p.method == 'cash' and p.status == 'pending' and p.kind == self.due_kind
                   for p in self.payments.all())


class Payment(models.Model):
    """One payment for one booking: online (SSLCommerz) or cash.
    A booking can have several online tries (the first card failed, the second one worked).
    Cash stays "pending" until the worker presses "Cash received"."""

    STATUS_CHOICES = [
        ('pending', 'Waiting'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='payments')
    KIND_CHOICES = [('advance', '20% advance'), ('final', 'Remaining amount')]
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default='advance')
    METHOD_CHOICES = [('online', 'Online'), ('cash', 'Cash')]
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='online')
    tran_id = models.CharField(max_length=60, unique=True)     # OUR number for this try
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    # the bank side, filled after a successful payment
    val_id = models.CharField(max_length=80, blank=True)
    bank_tran_id = models.CharField(max_length=80, blank=True)
    card_type = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'{self.tran_id} ({self.status})'


class BookingReview(models.Model):
    """The customer's stars and words about a finished booking. One per booking."""

    application = models.OneToOneField(Application, on_delete=models.CASCADE, related_name='review')
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'{self.rating} stars for {self.application}'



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
        ('more_info', 'More information needed'),   # the worker must add something and send it again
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


class SkillReview(models.Model):
    """One decision of a reviewer about one skill document, with the checklist.
    A new row is added every time, never changed, so the rows together are the history."""

    # the checklist: field name -> the text on the page (also used by the review view)
    CHECKS = {
        'file_readable': 'The file opens and is easy to read',
        'name_matches': "The name on the file is the worker's name",
        'skill_matches': 'The file proves this kind of work',
    }

    document = models.ForeignKey(SkillDocument, on_delete=models.CASCADE, related_name='reviews')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                 related_name='skill_reviews')
    decision = models.CharField(max_length=10, choices=SkillDocument.STATUS_CHOICES)
    file_readable = models.BooleanField(default=False)
    name_matches = models.BooleanField(default=False)
    skill_matches = models.BooleanField(default=False)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    @property
    def not_ticked(self):
        return [text for name, text in self.CHECKS.items() if not getattr(self, name)]

    def __str__(self):
        return f'{self.document} - {self.decision}'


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



        
