from decimal import Decimal

from django.urls import reverse

from .models import Application, Job, SkillDocument
from .test_booking_detail import Flow
from .tests import pdf


class DemoEditTests(Flow):

    def counter(self, app, price='', reply=''):
        self.client.force_login(self.worker)
        self.client.post(reverse('booking-counter', args=[app.pk]), {'price': price, 'reply': reply})
        app.refresh_from_db()

    def test_worker_counter_offer_accepted_by_customer(self):
        app = self.ask()
        self.counter(app, price='900', reply='Parts cost more')
        self.assertEqual((app.status, app.counter_price), ('pending', Decimal('900')))
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse('booking-detail', args=[app.pk])), 'Parts cost more')
        self.step(self.customer, app, 'accept-counter')
        self.assertEqual((app.status, app.price), ('booked', Decimal('900')))

    def test_only_the_right_person_can_counter_or_accept(self):
        app = self.ask()
        self.client.force_login(self.customer)
        response = self.client.post(reverse('booking-counter', args=[app.pk]), {'price': '1'})
        self.assertEqual(response.status_code, 404)
        self.counter(app, price='-5')
        self.assertIsNone(app.counter_price)
        self.step(self.customer, app, 'accept-counter')       # nothing was offered
        self.assertEqual(app.status, 'pending')

    def test_phone_is_hidden_until_the_worker_confirms(self):
        app = self.ask()
        self.client.force_login(self.worker)
        for url in (reverse('worker-dashboard'), reverse('job-applicants', args=[self.tap.pk])):
            self.assertNotContains(self.client.get(url), '01700000000')
        self.step(self.worker, app, 'confirm')
        self.assertContains(self.client.get(reverse('worker-dashboard')), '01700000000')

    def test_invoice_is_private_and_only_after_confirmation(self):
        app = self.ask()
        url = reverse('invoice', args=[app.pk])
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.step(self.worker, app, 'confirm')
        for person in (self.customer, self.worker):
            self.client.force_login(person)
            self.assertContains(self.client.get(url), 'INV-%d' % app.pk)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_a_service_with_history_cannot_be_deleted(self):
        app = self.ask()
        self.step(self.worker, app, 'confirm')
        self.step(self.worker, app, 'done')
        self.client.post(reverse('job-delete', args=[self.tap.pk]))
        self.assertTrue(Job.objects.filter(pk=self.tap.pk).exists())
        self.assertTrue(Application.objects.filter(pk=app.pk).exists())

    def test_one_category_for_all_added_documents(self):
        self.client.force_login(self.worker)
        before = SkillDocument.objects.count()
        data = {'category': self.plumbing.pk, 'form-TOTAL_FORMS': '2', 'form-INITIAL_FORMS': '0',
                'form-0-title': 'A', 'form-0-document': pdf('a.pdf'),
                'form-1-title': 'B', 'form-1-document': pdf('b.pdf')}
        self.client.post(reverse('skill-add'), data)
        added = SkillDocument.objects.order_by('-pk')[:2]
        self.assertEqual(SkillDocument.objects.count(), before + 2)
        self.assertEqual({d.category_id for d in added}, {self.plumbing.pk})
