from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from .models import Application, DeliveryAddress, Job
from .test_verification import Base
from .tests import verify


class BookingFlowTests(Base):

    def setUp(self):
        verify(self.worker, self.plumbing)
        self.tap = self.job('Tap', self.plumbing)
        DeliveryAddress.objects.create(user=self.customer, full_name='K', phone='01700000000', building='b',
                                       colony='c', region='Dhaka', city='Dhaka', area='a', address='x')

    def ask(self, when=None):
        self.client.force_login(self.customer)
        self.client.post(reverse('job-apply', args=[self.tap.pk]))
        app = Application.objects.get(status='cart')
        when = when or timezone.localtime() + timedelta(days=2)
        self.client.post(reverse('booking', args=[app.pk]),
                         {'action': 'book', 'scheduled_for': when.strftime('%Y-%m-%dT%H:%M')})
        app.refresh_from_db()
        return app

    def step(self, user, app, action):
        self.client.force_login(user)
        if action == 'done':                                      # the 20% advance comes first
            self.client.post(reverse('cash-received', args=[app.pk]))
        self.client.post(reverse('booking-action', args=[app.pk, action]))
        if action == 'done':                                      # then the customer confirms it
            self.client.force_login(app.applicant)
            self.client.post(reverse('booking-change', args=[app.pk, 'work-ok']))
            self.client.force_login(user)
        app.refresh_from_db()
        self.tap.refresh_from_db()

    def test_pending_booked_done_repost_and_book_again(self):
        app = self.ask()
        self.tap.refresh_from_db()
        self.assertEqual((app.status, self.tap.status), ('pending', 'pending'))
        self.assertFalse(Job.objects.visible().exists())
        self.step(self.customer, app, 'confirm')                  # only the worker may confirm
        self.assertEqual(app.status, 'pending')
        self.step(self.worker, app, 'confirm')
        self.assertEqual((app.status, self.tap.status), ('booked', 'booked'))
        self.step(self.worker, app, 'done')
        self.assertEqual((app.status, self.tap.status), ('completed', 'done'))
        self.client.post(reverse('job-repost', args=[self.tap.pk]))
        self.assertTrue(Job.objects.visible().exists())
        self.assertEqual(self.ask().status, 'pending')
        self.assertEqual(Application.objects.count(), 2)

    def test_decline_and_cancel_open_the_service_again(self):
        for user, action in ((self.worker, 'decline'), (self.customer, 'cancel')):
            self.step(user, self.ask(), action)
            self.assertEqual(self.tap.status, 'open')

    def test_time_must_be_in_the_future_and_inside_working_days(self):
        self.assertEqual(self.ask(timezone.localtime() - timedelta(days=1)).status, 'cart')
        Application.objects.all().delete()
        day = timezone.localtime() + timedelta(days=2)
        keys = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
        Profile.objects.create(user=self.worker, work_days=keys[(day.weekday() + 1) % 7])
        self.assertEqual(self.ask(day).status, 'cart')

    def test_booked_service_cannot_be_deleted_and_pages_open(self):
        app = self.ask()
        for url in ('my-applications', 'profileV'):
            self.assertEqual(self.client.get(reverse(url)).status_code, 200)
        self.client.force_login(self.worker)
        self.client.post(reverse('job-delete', args=[self.tap.pk]))
        self.assertTrue(Job.objects.filter(pk=self.tap.pk).exists())
        self.assertContains(self.client.get(reverse('worker-dashboard')), 'Confirm')
        self.assertContains(self.client.get(reverse('profileV')), 'Booking requests')
        self.assertContains(self.client.get(reverse('profileS')), 'Working days')
        