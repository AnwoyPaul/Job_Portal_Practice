from django.db.models import Count

from jobs.models import Category

def categories(request):
    return {
        'nav_categories': Category.objects.filter(is_active=True).annotate(
            job_count=Count('jobs')      # how many services are in each category
        )
    }


def notifications(request):
    # the number on the bell in the header (only for a logged-in user)
    if request.user.is_authenticated:
        from core.models import Notification
        return {'unread_count': Notification.objects.filter(
            user=request.user, read_at__isnull=True).count()}
    return {'unread_count': 0}
