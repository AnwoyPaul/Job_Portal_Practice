from django.contrib import admin
from django.urls import reverse


class ODDJobBDAdminSite(admin.AdminSite):

    site_header = 'ODDJobBD Admin'      # text in the top bar
    site_title = 'ODDJobBD Admin'       # text in the browser tab
    index_title = 'Dashboard'          # title of the front page

    # index() builds the front page. We add our numbers to its context.
    def index(self, request, extra_context=None):
        # imported here, not at the top: models are not ready when this file loads
        from django.contrib.auth import get_user_model
        from jobs.models import Application, Job

        User = get_user_model()
        user = request.user
        cards = []

        # a card is shown only if the person has permission to open that list
        if user.has_perm('accounts.view_customuser'):
            users_url = reverse('admin:accounts_customuser_changelist')
            cards += [
                {'label': 'Total users', 'value': User.objects.count(),
                 'url': users_url, 'tone': 'navy'},
                {'label': 'Workers', 'value': User.objects.filter(role='worker').count(),
                 'url': users_url + '?role__exact=worker', 'tone': 'green'},
                {'label': 'Customers', 'value': User.objects.filter(role='customer').count(),
                 'url': users_url + '?role__exact=customer', 'tone': 'blue'},
            ]
        if user.has_perm('jobs.view_job'):
            cards.append({'label': 'Services', 'value': Job.objects.count(),
                          'url': reverse('admin:jobs_job_changelist'), 'tone': 'amber'})

        latest_bookings = []
        if user.has_perm('jobs.view_application'):
            booked = Application.objects.filter(status='booked')
            cards.append({'label': 'Bookings', 'value': booked.count(),
                          'url': reverse('admin:jobs_application_changelist') + '?status__exact=booked',
                          'tone': 'green'})
            latest_bookings = booked.select_related('job', 'applicant').order_by('-id')[:5]

        extra_context = extra_context or {}
        extra_context['cards'] = cards
        extra_context['latest_bookings'] = latest_bookings
        return super().index(request, extra_context)