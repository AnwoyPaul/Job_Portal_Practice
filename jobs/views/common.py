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
