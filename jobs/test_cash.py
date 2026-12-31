from django.urls import reverse

from core.models import AuditLog, Notification

from .models import Application, Payment
from .test_booking_detail import Flow


class CashTests(Flow):
    """Cash: the customer says "I pay cash", the worker presses "Cash received"."""

    def setUp(self):
        super().setUp()
        self.app = self.ask()                                    # the price is 100
        super().step(self.worker, self.app, 'confirm')

    def cash(self, user):
        self.client.force_login(user)
        return self.client.post(reverse('cash-received', args=[self.app.pk]))

    def say_cash(self, kind='advance'):
        self.client.force_login(self.customer)
        self.client.post(reverse('booking-pay', args=[self.app.pk, kind]), {'method': 'cash'})

    def fresh(self):
        return Application.objects.get(pk=self.app.pk)

    def test_customer_promise_is_not_paid_until_the_worker_confirms(self):
        self.say_cash()
        self.say_cash()                                          # a second click makes no second row
        self.assertEqual(Payment.objects.count(), 1)
        self.assertFalse(self.fresh().advance_paid)
        self.assertTrue(self.fresh().cash_waiting)
        self.assertEqual(self.cash(self.customer).status_code, 404)      # the customer cannot confirm it
        self.cash(self.worker)
        payment = Payment.objects.get()
        self.assertEqual((payment.status, payment.method, str(payment.amount)), ('paid', 'cash', '20.00'))
        self.assertTrue(self.fresh().advance_paid)
        self.assertTrue(Notification.objects.filter(user=self.customer, message__contains='in cash').exists())
        self.assertTrue(AuditLog.objects.filter(action='payment.cash_received').exists())

    def test_work_cannot_be_finished_before_the_advance(self):
        self.client.force_login(self.worker)
        done = reverse('booking-action', args=[self.app.pk, 'done'])
        self.client.post(done)
        self.assertEqual(self.fresh().status, 'booked')
        self.cash(self.worker)
        self.client.post(done)
        self.assertEqual(self.fresh().status, 'completed')

    def test_double_click_and_the_rest_in_cash(self):
        self.cash(self.worker)
        self.cash(self.worker)                                   # nothing is due: no second payment
        self.assertEqual(Payment.objects.count(), 1)
        self.step(self.worker, self.app, 'done')
        page = self.client.get(reverse('worker-dashboard'))
        self.assertEqual(page.context['money'], {'received': 20, 'due': 80, 'later': 0})
        self.assertContains(page, 'Balance not paid yet')
        self.cash(self.worker)
        self.assertTrue(self.fresh().is_paid)
        self.assertEqual(self.client.get(reverse('worker-dashboard')).context['money']['received'], 100)

    def test_admin_payment_page(self):
        self.cash(self.worker)
        url = reverse('panel:payment_list')
        for user, code in ((self.boss, 200), (self.staff, 302), (self.customer, 302)):    # staff here has no group
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, code)
        self.client.force_login(self.boss)
        page = self.client.get(url + '?method=cash&status=paid')
        self.assertContains(page, 'CASH')
        self.assertEqual(page.context['totals']['cash'], 20)
        self.assertNotContains(self.client.get(url + '?method=online'), 'CASH')
        self.assertEqual(self.client.get(reverse('panel:dashboard')).status_code, 200)

    def test_reviewer_sees_a_wrong_category(self):
        self.tap.title = 'Change the wires'                      # ticked: "Plumb T", the text says wires
        self.electric.name = 'Wires'
        self.electric.save()
        self.assertEqual(self.tap.unticked_categories, [self.electric])
