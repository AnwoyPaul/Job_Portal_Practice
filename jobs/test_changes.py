from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import AuditLog, Notification

from .models import Application, BookingReview, Job, Payment
from .test_booking_detail import Flow
from .tests import verify


class ChangeTests(Flow):
    """A confirmed booking: another time, cancel, and the customer confirms the work."""

    def setUp(self):
        super().setUp()
        self.app = self.ask()                                    # the price is 100
        self.step(self.worker, self.app, 'confirm')
        self.old = self.app.scheduled_for
        self.later = timezone.localtime(self.old + timedelta(days=1))

    def change(self, user, action, **data):
        self.client.force_login(user)
        reply = self.client.post(reverse('booking-change', args=[self.app.pk, action]), data)
        self.app = Application.objects.get(pk=self.app.pk)
        self.tap.refresh_from_db()
        return reply

    def ask_time(self, user, when=None):
        return self.change(user, 'new-time', scheduled_for=(when or self.later).strftime('%Y-%m-%dT%H:%M'))

    def answer(self, user, action='accept-time'):
        return self.change(user, action, time=int(self.app.new_time.timestamp()))

    def done(self, user=None):
        """The worker presses "Mark work done" (and nobody confirms)."""
        self.client.force_login(user or self.worker)
        self.client.post(reverse('booking-action', args=[self.app.pk, 'done']))
        self.app = Application.objects.get(pk=self.app.pk)

    def advance(self):
        self.client.force_login(self.worker)
        self.client.post(reverse('cash-received', args=[self.app.pk]))

    # ---- new time
    def test_new_time_needs_the_other_side(self):
        for asks, answers in ((self.customer, self.worker), (self.worker, self.customer)):
            before = self.app.scheduled_for
            self.later += timedelta(days=1)
            self.ask_time(asks)
            self.assertEqual(self.app.scheduled_for, before)     # the old time stays
            self.answer(asks)                                    # I cannot accept my own question
            self.assertEqual(self.app.scheduled_for, before)
            self.answer(answers)
            self.assertEqual(self.app.scheduled_for, self.later.replace(second=0, microsecond=0))
            self.assertEqual((self.app.new_time, self.app.new_time_by), (None, ''))

    def test_keep_the_old_time(self):
        self.ask_time(self.customer)
        self.answer(self.worker, 'keep-time')
        self.assertEqual((self.app.scheduled_for, self.app.new_time), (self.old, None))

    def test_a_changed_question_is_not_accepted_by_accident(self):
        self.ask_time(self.customer)
        self.change(self.worker, 'accept-time', time=1)
        self.assertEqual(self.app.scheduled_for, self.old)

    def test_bad_times(self):
        self.ask_time(self.customer, timezone.localtime() - timedelta(days=1))
        self.assertIsNone(self.app.new_time)
        self.change(self.customer, 'new-time', scheduled_for='rubbish')
        self.assertIsNone(self.app.new_time)
        other = Application.objects.create(job=self.job('Pipe', self.plumbing), applicant=self.customer, price=100,
                                           status='booked', scheduled_for=self.later + timedelta(hours=1))
        self.ask_time(self.customer)                             # too near another confirmed job
        self.assertIsNone(self.app.new_time)
        Application.objects.filter(pk=other.pk).update(status='pending')
        self.ask_time(self.customer)
        Application.objects.filter(pk=other.pk).update(status='booked')
        self.answer(self.worker)                                 # the time was taken while the question waited
        self.assertEqual(self.app.scheduled_for, self.old)
        self.ask_time(self.customer, timezone.localtime(self.old + timedelta(hours=1)))
        self.assertIsNotNone(self.app.new_time)                  # my own old time is not a clash

    # ---- cancel
    def test_both_sides_can_cancel_with_a_reason(self):
        self.change(self.customer, 'cancel')
        self.assertEqual(self.app.status, 'booked')              # no reason, no cancel
        self.change(self.customer, 'cancel', reason='I am away')
        self.assertEqual((self.app.status, self.app.cancelled_by, self.tap.status), ('cancelled', 'customer', 'open'))
        self.assertTrue(Notification.objects.filter(user=self.worker, message__contains='I am away').exists())
        self.assertTrue(AuditLog.objects.filter(action='booking.cancelled').exists())
        self.assertFalse(Notification.objects.filter(user=self.boss, type='payment').exists())     # nothing was paid
        self.app = self.ask()
        self.step(self.worker, self.app, 'confirm')
        self.change(self.worker, 'cancel', reason='I am ill')
        self.assertEqual((self.app.status, self.app.cancelled_by), ('cancelled', 'worker'))
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse('booking-detail', args=[self.app.pk])), 'I am ill')

    def test_cancel_after_the_advance_tells_our_staff(self):
        self.advance()
        self.change(self.customer, 'cancel', reason='Changed my mind')
        self.assertTrue(Notification.objects.filter(user=self.boss, message__contains='already paid ৳20').exists())
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse('booking-detail', args=[self.app.pk])), 'Our staff will contact you')
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('worker-dashboard')), '(cancelled)')

    def test_cancel_closes_a_cash_promise(self):
        self.client.force_login(self.customer)
        self.client.post(reverse('booking-pay', args=[self.app.pk, 'advance']), {'method': 'cash'})
        self.change(self.customer, 'cancel', reason='x')
        self.assertEqual(Payment.objects.get().status, 'cancelled')
        self.advance()
        self.assertEqual(self.app.paid_total, 0)

    @override_settings(SSLCOMMERZ_STORE_ID='x', SSLCOMMERZ_STORE_PASSWORD='y')
    def test_online_payment_that_arrives_after_the_cancel(self):
        Payment.objects.create(application=self.app, kind='advance', tran_id='T1', amount=20)
        self.change(self.customer, 'cancel', reason='x')
        with patch('jobs.views.payments.requests.get') as get:
            get.return_value.json.return_value = {'status': 'VALID', 'tran_id': 'T1', 'amount': '20.00'}
            self.client.post(reverse('payment-success'), {'tran_id': 'T1', 'val_id': 'v'})
        self.assertEqual(Payment.objects.get().status, 'paid')
        self.assertTrue(Notification.objects.filter(user=self.boss, message__contains='already paid').exists())

    # ---- the work is finished
    def test_the_customer_confirms_the_work(self):
        self.advance()
        self.done()
        self.assertEqual((self.app.status, self.app.due_kind), ('booked', ''))
        self.assertEqual(self.change(self.worker, 'work-ok').status_code, 404)       # not the worker
        self.done()                                              # pressing again does not help him
        self.assertEqual(self.app.status, 'booked')
        for user in (self.customer, self.worker):                # too late to cancel or move it
            self.change(user, 'cancel', reason='x')
            self.ask_time(user)
        self.assertEqual((self.app.status, self.app.new_time), ('booked', None))
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse('booking-detail', args=[self.app.pk])), 'Yes, the work is finished')
        self.assertContains(self.client.get(reverse('my-applications')), 'Confirm the work')
        self.change(self.customer, 'work-ok')
        self.assertEqual((self.app.status, self.app.due_kind, self.tap.status), ('completed', 'final', 'done'))

    def test_not_finished_yet(self):
        self.change(self.customer, 'work-ok')                    # the worker did not say it is finished
        self.assertEqual(self.app.status, 'booked')
        self.advance()
        self.done()
        self.change(self.customer, 'work-not-ok')
        self.assertEqual((self.app.status, self.app.work_done_at), ('booked', None))
        self.assertTrue(Notification.objects.filter(user=self.worker, message__contains='not finished yet').exists())

    def test_worker_can_finish_alone_after_two_days(self):
        self.advance()
        self.done()
        Application.objects.filter(pk=self.app.pk).update(work_done_at=timezone.now() - timedelta(hours=49))
        self.assertContains(self.client.get(reverse('worker-dashboard')), 'No answer, finish it')
        self.done()
        self.assertEqual(self.app.status, 'completed')

    def test_strangers_and_wrong_actions(self):
        stranger = get_user_model().objects.create_user('stranger', password='x', role='customer')
        for action in ('cancel', 'new-time', 'work-ok'):
            self.assertEqual(self.change(stranger, action, reason='x').status_code, 404)
        self.assertEqual(self.change(self.customer, 'nonsense').status_code, 404)
        self.assertEqual(self.client.get(reverse('booking-change', args=[self.app.pk, 'cancel'])).status_code, 405)
        self.assertEqual(self.app.status, 'booked')

    def test_pages_show_the_question(self):
        self.ask_time(self.customer)
        self.client.force_login(self.worker)
        page = self.client.get(reverse('worker-dashboard'))
        self.assertContains(page, 'asks for a new time')
        self.assertContains(page, 'Accept the new time')
        self.ask_time(self.worker)
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse('my-applications')), 'Answer the new time')
        self.assertContains(self.client.get(reverse('booking-detail', args=[self.app.pk])), 'Accept the new time')


class FilterTests(Flow):
    """The filters of the service list and the numbers on a card."""

    def setUp(self):
        super().setUp()
        self.cheap, self.dear = self.job('Cheap', self.plumbing), self.job('Dear', self.plumbing)
        Job.objects.filter(pk=self.cheap.pk).update(salary=50, location='Mirpur, Dhaka')
        Job.objects.filter(pk=self.dear.pk).update(salary=900, location='Uttara, Dhaka')
        verify(self.worker, self.electric)
        self.dear.categories.add(self.electric)                  # two categories must not double the numbers
        for job, stars in ((self.cheap, 3), (self.dear, 5), (self.dear, 4)):
            app = Application.objects.create(job=job, applicant=self.customer, status='completed', price=1)
            BookingReview.objects.create(application=app, rating=stars)

    def names(self, **query):
        page = self.client.get(reverse('job-list'), query)
        self.assertEqual(page.status_code, 200)
        return [job.title for job in page.context['all_jobs']]

    def test_filters(self):
        self.assertEqual(self.names(max='60'), ['Cheap'])
        self.assertEqual(self.names(min='800', max='1000'), ['Dear'])
        self.assertEqual(self.names(stars='4'), ['Dear'])
        self.assertEqual(sorted(self.names(stars='3')), ['Cheap', 'Dear'])
        self.assertEqual(self.names(area='mirpur'), ['Cheap'])
        self.assertEqual(self.names(area='mirpur', min='800'), [])
        self.assertEqual(self.names(sort='rating'), ['Dear', 'Cheap', 'Tap'])      # no review = last
        self.assertEqual(self.names(sort='rating', q='e', category=self.plumbing.slug)[:2], ['Dear', 'Cheap'])

    def test_bad_values_are_ignored(self):
        for bad in ('nan', 'inf', '-5', '1e99', 'abc', ' '):
            self.assertEqual(len(self.names(min=bad, max=bad, stars=bad)), 3)

    def test_card_numbers(self):
        dear = Job.objects.with_rating().get(pk=self.dear.pk)
        self.assertEqual((dear.stars, dear.review_total, dear.done_total), (4.5, 2, 2))
        for url in (reverse('job-list'), reverse('worker-profile', args=[self.worker.pk])):
            self.client.force_login(self.customer)
            page = self.client.get(url)
            self.assertContains(page, '(2 reviews)')
            self.assertContains(page, '2 jobs done')
            self.assertContains(page, 'No reviews yet')
