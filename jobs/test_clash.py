from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from .models import Application
from .test_booking_detail import Flow


class ClashTests(Flow):
    """One worker, two services, two requests near the same time."""

    def setUp(self):
        super().setUp()
        self.when = timezone.now() + timedelta(days=2)
        self.first = self.request_at(self.tap, 0)

    def request_at(self, job, hours, **more):
        return Application.objects.create(job=job, applicant=self.customer, status='pending', price=100,
                                          scheduled_for=self.when + timedelta(hours=hours), **more)

    def act(self, user, app, action):
        self.client.force_login(user)
        self.client.post(reverse('booking-action', args=[app.pk, action]))
        app.refresh_from_db()
        return app.status

    def test_only_one_of_two_close_requests_can_be_confirmed(self):
        close = self.request_at(self.job('Pipe', self.plumbing), 1)
        later = self.request_at(self.job('Sink', self.plumbing), 2)       # exactly 2 hours later is fine
        self.assertEqual(self.act(self.worker, self.first, 'confirm'), 'booked')
        self.assertEqual(self.act(self.worker, close, 'confirm'), 'pending')
        self.assertEqual(self.act(self.worker, later, 'confirm'), 'booked')

    def test_accepting_the_workers_price_is_checked_too(self):
        close = self.request_at(self.job('Pipe', self.plumbing), -1, counter_price=90)
        self.act(self.worker, self.first, 'confirm')
        self.assertEqual(self.act(self.customer, close, 'accept-counter'), 'pending')

    def test_customer_cannot_ask_for_a_taken_time(self):
        self.act(self.worker, self.first, 'confirm')
        cart = Application.objects.create(job=self.job('Pipe', self.plumbing), applicant=self.customer, price=100)
        self.client.force_login(self.customer)
        for hours, status in ((1, 'cart'), (5, 'pending')):
            when = timezone.localtime(self.when + timedelta(hours=hours))
            self.client.post(reverse('booking', args=[cart.pk]),
                             {'action': 'book', 'scheduled_for': when.strftime('%Y-%m-%dT%H:%M')})
            cart.refresh_from_db()
            self.assertEqual(cart.status, status)

    def test_admin_cannot_make_a_clash(self):
        close = self.request_at(self.job('Pipe', self.plumbing), 1)
        self.act(self.worker, self.first, 'confirm')
        self.client.force_login(self.boss)
        self.client.post(reverse('panel:booking_status', args=[close.pk]), {'status': 'booked'})
        close.refresh_from_db()
        self.assertEqual(close.status, 'pending')

    def test_a_finished_job_frees_the_time(self):
        close = self.request_at(self.job('Pipe', self.plumbing), 1)
        Application.objects.filter(pk=self.first.pk).update(status='completed')
        self.assertEqual(self.act(self.worker, close, 'confirm'), 'booked')
