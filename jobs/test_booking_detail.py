from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from core.models import Notification

from .models import Application, BookingReview, DeliveryAddress, Job, SkillDocument
from .test_verification import Base
from .tests import pdf, png, skill_data, verify


class Flow(Base):
    """A verified worker with one service, and a customer who has an address."""

    def setUp(self):
        verify(self.worker, self.plumbing)
        self.tap = self.job('Tap', self.plumbing)
        DeliveryAddress.objects.create(user=self.customer, full_name='K', phone='01700000000', building='b',
                                       colony='c', region='Dhaka', city='Dhaka', area='a', address='x')

    def ask(self, offer=''):
        self.client.force_login(self.customer)
        self.client.post(reverse('job-apply', args=[self.tap.pk]))
        app = Application.objects.get(status='cart')
        when = timezone.localtime() + timedelta(days=2)
        self.client.post(reverse('booking', args=[app.pk]),
                         {'action': 'book', 'scheduled_for': when.strftime('%Y-%m-%dT%H:%M'), 'offer': offer})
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


class DeskTests(Flow):
    """The sidebar pages of the worker and the customer."""

    def lists(self, page, name):
        return {x[1]: len(x[3]) for x in page.context[name]}

    def test_worker_sees_unpaid_and_closed_services_in_their_own_lists(self):
        app = self.ask()
        desk = reverse('worker-dashboard')
        self.client.force_login(self.worker)
        self.assertEqual(self.lists(self.client.get(desk), 'groups'), {'pending': 1, 'booked': 0, 'due': 0, 'completed': 0})
        self.step(self.worker, app, 'confirm')
        self.assertEqual(self.lists(self.client.get(desk), 'groups'), {'pending': 0, 'booked': 1, 'due': 1, 'completed': 0})
        self.step(self.worker, app, 'done')
        page = self.client.get(desk)
        self.assertEqual(self.lists(page, 'groups'), {'pending': 0, 'booked': 0, 'due': 1, 'completed': 1})
        self.assertContains(page, reverse('job-repost', args=[self.tap.pk]))
        for name in ('myjobs', 'skill-list'):                      # the same sidebar
            self.assertContains(self.client.get(reverse(name)), f'{desk}#due')

    def test_customer_can_choose_one_list(self):
        app = self.ask()
        url = reverse('my-applications')
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(url), reverse('booking-chat', args=[app.pk]))
        self.assertEqual(len(self.client.get(url + '?show=due').context['my_applications']), 0)
        self.step(self.worker, app, 'confirm')
        self.client.force_login(self.customer)
        page = self.client.get(url + '?show=due')
        self.assertEqual(page.context['my_applications'], [app])
        self.assertContains(page, 'Pay the advance')
        self.assertEqual(len(self.client.get(url + '?show=wrong').context['my_applications']), 1)


class JobStatusTests(Flow):

    def test_list_shows_open_assigned_and_completed_to_everybody(self):
        for who in (None, self.customer):
            self.client.logout()
            if who:
                self.client.force_login(who)
            self.assertContains(self.client.get(reverse('job-list')), 'job-status open')
        app = self.ask()
        self.client.logout()
        page = self.client.get(reverse('job-list'))
        self.assertContains(page, 'Tap')                           # still listed while a request is pending
        self.assertContains(page, 'job-status assigned')
        self.step(self.worker, app, 'confirm')
        self.client.logout()
        self.assertContains(self.client.get(reverse('job-list')), 'Closed')
        self.step(self.worker, app, 'done')
        self.client.logout()
        page = self.client.get(reverse('job-list'))
        self.assertContains(page, 'job-status closed')
        self.assertContains(page, 'Closed')
        self.client.post(reverse('job-repost', args=[self.tap.pk]))     # the worker is logged out here: nothing happens
        self.client.force_login(self.worker)
        self.client.post(reverse('job-repost', args=[self.tap.pk]))
        self.client.logout()
        self.assertContains(self.client.get(reverse('job-list')), 'job-status open')

    def test_open_services_come_first_and_only_open_ones_can_be_booked(self):
        other = self.job('Zebra', self.plumbing)
        self.ask()                                                 # Tap is now assigned
        self.client.logout()
        titles = [j.title for j in self.client.get(reverse('job-list')).context['all_jobs']]
        self.assertEqual(titles, ['Zebra', 'Tap'])
        self.client.force_login(self.customer)
        page = self.client.get(reverse('job-details', args=[self.tap.pk]))
        self.assertContains(page, 'Assigned')
        self.client.post(reverse('job-apply', args=[self.tap.pk]))
        self.assertEqual(Application.objects.filter(status='cart').count(), 0)
        self.assertEqual(self.client.get(reverse('job-details', args=[other.pk])).status_code, 200)

    def test_details_page_is_open_to_visitors_for_assigned_and_completed(self):
        app = self.ask()
        self.step(self.worker, app, 'confirm')
        self.step(self.worker, app, 'done')
        self.client.logout()
        page = self.client.get(reverse('job-details', args=[self.tap.pk]))
        self.assertContains(page, 'Closed')
        self.assertNotContains(page, 'Add to cart')


class OfferTests(Flow):

    def test_offer_is_sent_and_accepted_by_confirming(self):
        app = self.ask(offer='70')                                  # listed price is 100
        self.assertEqual((app.status, app.offer_price, app.amount), ('pending', Decimal('70.00'), Decimal('100')))
        told = Notification.objects.get(user=self.worker)
        self.assertEqual(told.type, 'offer')
        self.assertIn('offers', told.message)
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('worker-dashboard')), 'Accept offer and confirm')
        self.step(self.worker, app, 'confirm')
        self.assertEqual((app.status, app.amount), ('booked', Decimal('70.00')))
        self.assertEqual(str(app.advance_due), '14.00')            # 20% of the agreed 70
        self.assertIn('14', Notification.objects.filter(user=self.customer).last().message)

    def test_wrong_offers_are_refused(self):
        for bad in ('40', 'abc', '-5', 'nan', '1e99'):
            self.client.force_login(self.customer)
            self.client.post(reverse('job-apply', args=[self.tap.pk]))
            app = Application.objects.get(status='cart')
            self.client.post(reverse('booking', args=[app.pk]), {
                'action': 'book', 'offer': bad,
                'scheduled_for': (timezone.localtime() + timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')})
            app.refresh_from_db()
            self.assertEqual(app.status, 'cart', bad)
        self.assertEqual(Application.objects.count(), 1)

    def test_same_as_listed_price_is_no_offer_and_decline_keeps_price(self):
        app = self.ask(offer='100')
        self.assertIsNone(app.offer_price)
        self.step(self.worker, app, 'decline')
        self.assertEqual(app.status, 'cancelled')

    def test_checkout_page_has_the_offer_box(self):
        self.client.force_login(self.customer)
        self.client.post(reverse('job-apply', args=[self.tap.pk]))
        app = Application.objects.get(status='cart')
        self.assertContains(self.client.get(reverse('booking', args=[app.pk])), 'name="offer"')


class BookingPageTests(Flow):

    def test_only_the_customer_opens_the_booking_page(self):
        app = self.ask()
        url = reverse('booking-detail', args=[app.pk])
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        for user in (self.worker, self.staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_confirm_sends_the_customer_to_the_booking_page(self):
        app = self.ask()
        self.step(self.worker, app, 'confirm')
        note = Notification.objects.filter(user=self.customer).last()
        self.assertEqual(note.link, reverse('booking-detail', args=[app.pk]))
        self.client.force_login(self.customer)
        page = self.client.get(reverse('my-applications'))
        self.assertContains(page, reverse('booking-detail', args=[app.pk]))

    def test_progress_steps(self):
        app = self.ask()
        self.step(self.worker, app, 'confirm')
        self.client.force_login(self.customer)
        steps = dict(self.client.get(reverse('booking-detail', args=[app.pk])).context['steps'])
        self.assertEqual(
            [steps[k] for k in ('Request sent', 'Worker confirmed', '20% advance paid', 'Work done', 'Fully paid', 'Reviewed')],
            [True, True, False, False, False, False])


class ReviewTests(Flow):

    def finished(self):
        app = self.ask()
        self.step(self.worker, app, 'confirm')
        self.step(self.worker, app, 'done')
        self.client.force_login(self.customer)
        return app

    def send(self, app, **data):
        return self.client.post(reverse('booking-detail', args=[app.pk]), data)

    def test_review_form_appears_only_when_the_work_is_done(self):
        app = self.ask()
        self.step(self.worker, app, 'confirm')
        self.client.force_login(self.customer)
        self.assertIsNone(self.client.get(reverse('booking-detail', args=[app.pk])).context['form'])
        self.send(app, rating=5, comment='x')
        self.assertFalse(BookingReview.objects.exists())

    def test_customer_reviews_once_and_everybody_sees_it(self):
        app = self.finished()
        self.assertRedirects(self.send(app, rating=4, comment='On time and neat.'),
                             reverse('booking-detail', args=[app.pk]))
        review = BookingReview.objects.get()
        self.assertEqual((review.rating, review.application), (4, app))
        self.assertTrue(Notification.objects.filter(user=self.worker, type='review').exists())
        self.send(app, rating=1, comment='again')                     # a second review is not possible
        self.assertEqual(BookingReview.objects.count(), 1)
        # worker dashboard
        self.client.force_login(self.worker)
        page = self.client.get(reverse('worker-dashboard'))
        self.assertContains(page, 'On time and neat.')
        self.assertEqual(page.context['rating']['total'], 1)
        # service page: visitors too, and it stays after the worker reposts the service
        self.client.post(reverse('job-repost', args=[self.tap.pk]))
        self.client.logout()
        page = self.client.get(reverse('job-details', args=[self.tap.pk]))
        self.assertContains(page, 'On time and neat.')
        self.assertContains(page, 'job-status open')
        self.assertEqual(float(page.context['rating']['average']), 4.0)

    def test_rating_must_be_one_to_five(self):
        app = self.finished()
        for bad in ('0', '6', '', 'abc'):
            self.send(app, rating=bad, comment='x')
        self.assertFalse(BookingReview.objects.exists())

    def test_only_the_customer_can_review(self):
        app = self.finished()
        self.client.force_login(self.worker)
        self.assertEqual(self.send(app, rating=5).status_code, 404)
        self.assertFalse(BookingReview.objects.exists())

    def test_admin_can_read_reviews(self):
        app = self.finished()
        self.send(app, rating=5, comment='good')
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get('/admin/jobs/bookingreview/').status_code, 200)


class SkillAddPageTests(Base):

    def row(self, title, **extra):
        return {'title': title, 'category': self.plumbing.pk, 'details': '', 'document': pdf(), **extra}

    def test_several_documents_with_one_send(self):
        self.client.force_login(self.worker)
        response = self.client.post(reverse('skill-add'), skill_data(
            self.row('First'), self.row('Second', document=png('b.png')), self.row('Third')))
        self.assertRedirects(response, reverse('skill-list'), fetch_redirect_response=False)
        self.assertEqual(SkillDocument.objects.filter(worker=self.worker, status='pending').count(), 3)
        self.assertEqual(Notification.objects.filter(user=self.rev).count(), 3)

    def test_an_untouched_row_is_ignored_and_an_empty_send_is_refused(self):
        self.client.force_login(self.worker)
        self.client.post(reverse('skill-add'), skill_data(self.row('Only'), {}))
        self.assertEqual(SkillDocument.objects.count(), 1)
        response = self.client.post(reverse('skill-add'), skill_data({}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SkillDocument.objects.count(), 1)

    def test_one_bad_row_saves_nothing(self):
        self.client.force_login(self.worker)
        response = self.client.post(reverse('skill-add'), skill_data(self.row('Good'), {**self.row('x'), 'title': ''}))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SkillDocument.objects.exists())

    def test_ten_documents_in_total(self):
        for i in range(8):
            SkillDocument.objects.create(worker=self.worker, title=f'P{i}', document=pdf())
        self.client.force_login(self.worker)
        page = self.client.get(reverse('skill-add'))
        self.assertEqual(page.context['slots'], 2)
        self.assertContains(page, 'id="add-row"')
        self.assertEqual(self.client.post(reverse('skill-add'), skill_data(
            self.row('a'), self.row('b'), self.row('c'))).status_code, 200)
        self.assertEqual(SkillDocument.objects.count(), 8)
        self.client.post(reverse('skill-add'), skill_data(self.row('a'), self.row('b')))
        self.assertEqual(SkillDocument.objects.count(), 10)

    def test_there_is_no_send_and_add_another_button(self):
        self.client.force_login(self.worker)
        page = self.client.get(reverse('skill-add'))
        self.assertNotContains(page, 'Send and add another')
        self.assertContains(page, 'Add another document')
        self.assertEqual(page.content.decode().count('class="submit-btn"'), 1)

