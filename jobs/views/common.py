"""Small helpers that more than one views file uses."""
from django.contrib.auth import get_user_model
from django.db.models import Prefetch, Q
from django.urls import reverse

from core.models import Notification

from ..models import Application, Job, SkillDocument


# the approved skill documents of each poster, loaded once for all cards (used by user.is_verified)
APPROVED_SKILLS = Prefetch(
    'posted_by__skill_documents',
    queryset=SkillDocument.objects.filter(status='approved'),
    to_attr='approved_skills',
)


def reviewers(worker_id):
    """Every admin and Skill Reviewer, except the worker himself."""
    codename = 'review_skilldocument'
    return (
        get_user_model().objects
        .filter(
            Q(is_superuser=True)
            | Q(is_staff=True, groups__permissions__codename=codename)
            | Q(is_staff=True, user_permissions__codename=codename),
            is_active=True,
        )
        .exclude(pk=worker_id)                # nobody reviews their own work
        .distinct()
    )


def can_see_worker(viewer, worker):
    """Who may open a worker's profile and approved documents."""
    if not viewer.is_authenticated or worker.role != 'worker':
        return False
    if viewer == worker or viewer.has_perm('jobs.view_skilldocument'):
        return True
    return worker.is_active and (
        Job.objects.public().filter(posted_by=worker).exists()
        or Application.objects.filter(
            applicant=viewer, job__posted_by=worker, status__in=('pending', 'booked', 'completed')
        ).exists()
    )


def approved_documents(worker):
    return (
        SkillDocument.objects
        .filter(worker=worker, status='approved', category__isnull=False)
        .select_related('category')
    )


def tell(person, app, start, page, args=()):
    Notification.send(person, 'booking', f'{start}: {app.job.title}.', reverse(page, args=args))


def unread_chats(user):
    """{booking id: "New message from ..."} for the booking chats this person has not opened yet."""
    start = reverse('booking-chat', args=[0])[:-2]                    # ".../booking/" without "0/"
    notes = Notification.objects.filter(user=user, type='chat', read_at__isnull=True, link__startswith=start)
    return {int(n.link.strip('/').split('/')[-1]): n.message for n in notes}


def worker_desk(user):
    """The lists of the worker's dashboard. The sidebar shows them with their numbers on three pages:
    dashboard, my services and skill documents."""
    # one query for all bookings, then sort them into lists with plain Python
    rows = list(Application.objects.filter(job__posted_by=user, status__in=('pending', 'booked', 'completed'))
                .select_related('job', 'applicant__address', 'review').prefetch_related('payments')
                .order_by('scheduled_for', 'id'))
    by_status = lambda status: [a for a in rows if a.status == status]
    return {
        # title, key, icon, bookings
        'groups': [
            ('New requests', 'pending', 'bell', by_status('pending')),
            ('Jobs to do', 'booked', 'calendar', by_status('booked')),
            ('Payments due', 'due', 'tag', [a for a in rows if a.due_kind]),       # money to collect now
            ('Finished', 'completed', 'check', by_status('completed')[::-1]),      # newest first
        ],
        'reposts': Job.objects.filter(posted_by=user, status='done'),
    }
