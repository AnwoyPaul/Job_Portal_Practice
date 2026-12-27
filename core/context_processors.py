from django.db.models import Count

from jobs.models import Category

def categories(request):
    return {
        'nav_categories': Category.objects.filter(is_active=True).annotate(
            job_count=Count('jobs')      # how many services are in each category
        )
    }
