from unittest import mock

import requests
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

from core.models import Notification

from .models import Application, DeliveryAddress, Payment
from .test_verification import PW, Base
from .tests import verify

User = get_user_model()

SANDBOX = override_settings(
    SSLCOMMERZ_STORE_ID='teststore', SSLCOMMERZ_STORE_PASSWORD='testpass', SSLCOMMERZ_SANDBOX=True)


class FakeReply:
    # what requests.post(...) / requests.get(...) return: only .json() is used
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


GATEWAY = FakeReply({'status': 'SUCCESS', 'GatewayPageURL': 'https://sandbox.sslcommerz.com/pay/abc'})


@SANDBOX
class PaymentTests(Base):

    def setUp(self):
        verify(self.worker, self.plumbing)
        self.tap = self.job('Tap', self.plumbing)
        DeliveryAddress.objects.create(user=self.customer, full_name='K', phone='01700000000', building='b',
                                       colony='c', region='Dhaka', city='Dhaka', area='a', address='x')
        # a booking the worker has already confirmed (price 100)
        self.app = Application.objects.create(job=self.tap, applicant=self.customer, status='booked', price=100)

    def pay(self, user=None, kind='advance'):
        self.client.force_login(user or self.customer)
        return self.client.post(reverse('booking-pay', args=[self.app.pk, kind]))

    def started(self, kind='advance'):
        # start a payment and give back the newest Payment row
        with mock.patch('requests.post', return_value=GATEWAY):
            self.pay(kind=kind)
        return Payment.objects.first()

    def valid(self, payment, **change):
        data = {'status': 'VALID', 'tran_id': payment.tran_id, 'amount': str(payment.amount), 'currency_type': 'BDT',
                'val_id': 'V1', 'bank_tran_id': 'B1', 'card_type': 'VISA-Dutch Bangla'}
        data.update(change)
        return FakeReply(data)

    def back(self, payment, reply, url='payment-success'):
        # the customer's browser returns from SSLCommerz. No login: it is a cross-site POST without our cookie.
        self.client.logout()
        with mock.patch('requests.get', return_value=reply) as check:
            response = self.client.post(reverse(url), {'tran_id': payment.tran_id, 'val_id': 'V1'})
        payment.refresh_from_db()
        return response, check

    # ---------- starting
    def test_pay_goes_to_the_gateway_page(self):
        with mock.patch('requests.post', return_value=GATEWAY) as post:
            response = self.pay()
        self.assertRedirects(response, 'https://sandbox.sslcommerz.com/pay/abc', fetch_redirect_response=False)
        payment = Payment.objects.get()
        self.assertEqual((payment.status, payment.kind, str(payment.amount), payment.application), ('pending', 'advance', '20.00', self.app))
        sent = post.call_args.kwargs['data']
        self.assertEqual(post.call_args.args[0], 'https://sandbox.sslcommerz.com/gwprocess/v4/api.php')
        self.assertEqual((sent['tran_id'], sent['total_amount'], sent['currency']), (payment.tran_id, '20.00', 'BDT'))
        self.assertTrue(sent['success_url'].endswith(reverse('payment-success')))
        self.assertTrue(sent['fail_url'].endswith(reverse('payment-fail')))
        self.assertTrue(sent['cancel_url'].endswith(reverse('payment-cancel')))

    def test_live_server_is_used_when_sandbox_is_off(self):
        with override_settings(SSLCOMMERZ_SANDBOX=False), mock.patch('requests.post', return_value=GATEWAY) as post:
            self.pay()
        self.assertIn('securepay.sslcommerz.com', post.call_args.args[0])

    def test_the_advance_needs_a_confirmed_booking(self):
        for status in ('cart', 'pending', 'completed', 'cancelled'):
            Application.objects.filter(pk=self.app.pk).update(status=status)
            with mock.patch('requests.post') as post:
                self.pay()
            post.assert_not_called()
        self.assertFalse(Payment.objects.exists())

    def test_the_rest_needs_finished_work(self):
        for status in ('pending', 'booked', 'cancelled'):
            Application.objects.filter(pk=self.app.pk).update(status=status)
            with mock.patch('requests.post') as post:
                self.pay(kind='final')
            post.assert_not_called()
        self.assertFalse(Payment.objects.exists())

    def test_advance_then_work_then_the_rest(self):
        advance = self.started()
        self.back(advance, self.valid(advance))
        self.app = Application.objects.get(pk=self.app.pk)
        self.assertEqual((self.app.advance_paid, self.app.is_paid), (True, False))
        self.assertEqual((str(self.app.paid_total), str(self.app.balance)), ('20.00', '80.00'))
        Application.objects.filter(pk=self.app.pk).update(status='completed')
        final = self.started(kind='final')
        self.assertEqual((final.kind, str(final.amount)), ('final', '80.00'))
        self.back(final, self.valid(final))
        self.app = Application.objects.get(pk=self.app.pk)
        self.assertTrue(self.app.is_paid)
        self.assertEqual(Payment.objects.filter(status='paid').count(), 2)

    def test_unknown_kind_is_404(self):
        self.assertEqual(self.pay(kind='tip').status_code, 404)

    def test_only_the_customer_can_pay(self):
        other = User.objects.create_user('other', password=PW, role='customer')
        self.assertEqual(self.pay(other).status_code, 404)
        self.assertEqual(self.pay(self.worker).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.post(reverse('booking-pay', args=[self.app.pk, 'advance'])).status_code, 302)
        self.assertFalse(Payment.objects.exists())

    def test_pay_needs_post(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse('booking-pay', args=[self.app.pk, 'advance'])).status_code, 405)

    def test_gateway_error_is_handled(self):
        for reply in (FakeReply({'status': 'FAILED', 'failedreason': 'bad store'}), requests.ConnectionError('down')):
            Payment.objects.all().delete()
            kwargs = {'side_effect': reply} if isinstance(reply, Exception) else {'return_value': reply}
            with mock.patch('requests.post', **kwargs):
                response = self.pay()
            self.assertRedirects(response, reverse('booking-detail', args=[self.app.pk]))
            self.assertEqual(Payment.objects.get().status, 'failed')

    @override_settings(SSLCOMMERZ_STORE_ID='', SSLCOMMERZ_STORE_PASSWORD='')
    def test_not_set_up(self):
        with mock.patch('requests.post') as post:
            self.assertRedirects(self.pay(), reverse('booking-detail', args=[self.app.pk]))
        post.assert_not_called()
        self.assertFalse(Payment.objects.exists())

    def test_already_paid_cannot_pay_twice(self):
        payment = self.started()
        self.back(payment, self.valid(payment))
        with mock.patch('requests.post') as post:
            self.pay()
        post.assert_not_called()
        self.assertEqual(Payment.objects.count(), 1)

    # ---------- coming back
    def test_valid_payment_is_marked_paid_and_both_are_told(self):
        payment = self.started()
        response, check = self.back(payment, self.valid(payment))
        self.assertRedirects(response, reverse('booking-detail', args=[self.app.pk]), fetch_redirect_response=False)
        self.assertEqual((payment.status, payment.val_id, payment.bank_tran_id), ('paid', 'V1', 'B1'))
        self.assertIsNotNone(payment.paid_at)
        self.assertTrue(Application.objects.get(pk=self.app.pk).advance_paid)
        self.assertEqual(check.call_args.args[0], 'https://sandbox.sslcommerz.com/validator/api/validationserverAPI.php')
        self.assertEqual(check.call_args.kwargs['params']['val_id'], 'V1')
        self.assertEqual(Notification.objects.filter(user=self.worker, type='payment').count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.customer, type='payment').count(), 1)

    def test_reload_does_not_pay_or_notify_twice(self):
        payment = self.started()
        self.back(payment, self.valid(payment))
        _, check = self.back(payment, self.valid(payment))
        check.assert_not_called()
        self.assertEqual(Notification.objects.filter(type='payment').count(), 2)
        self.assertEqual(Payment.objects.filter(status='paid').count(), 1)

    def test_wrong_answers_from_the_bank_are_not_accepted(self):
        payment = self.started()
        for change in ({'amount': '10.00'}, {'amount': '100.00'}, {'tran_id': 'OTHER'}, {'status': 'INVALID_TRANSACTION'},
                       {'currency_type': 'USD'}, {'amount': 'abc'}):
            Payment.objects.filter(pk=payment.pk).update(status='pending')
            self.back(payment, self.valid(payment, **change))
            self.assertEqual(payment.status, 'failed', change)
        self.assertFalse(Application.objects.get(pk=self.app.pk).is_paid)
        self.assertFalse(Notification.objects.filter(type='payment').exists())

    def test_bank_check_cannot_be_reached(self):
        payment = self.started()
        self.client.logout()
        with mock.patch('requests.get', side_effect=requests.Timeout('slow')):
            response = self.client.post(reverse('payment-success'), {'tran_id': payment.tran_id, 'val_id': 'V1'})
        self.assertRedirects(response, reverse('booking-detail', args=[self.app.pk]), fetch_redirect_response=False)
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'pending')              # not paid, can be checked again
        self.assertFalse(Notification.objects.filter(type='payment').exists())

    def test_unknown_number_and_get_do_nothing(self):
        with mock.patch('requests.get') as check:
            self.client.post(reverse('payment-success'), {'tran_id': 'nope', 'val_id': 'x'})
            self.client.get(reverse('payment-success'))
        check.assert_not_called()

    def test_fail_and_cancel(self):
        for url, status in (('payment-fail', 'failed'), ('payment-cancel', 'cancelled')):
            Payment.objects.all().delete()
            payment = self.started()
            response, _ = self.back(payment, None, url)
            self.assertRedirects(response, reverse('booking-detail', args=[self.app.pk]), fetch_redirect_response=False)
            self.assertEqual(payment.status, status)

    def test_a_paid_payment_cannot_be_turned_into_failed(self):
        payment = self.started()
        self.back(payment, self.valid(payment))
        self.back(payment, None, 'payment-fail')
        self.assertEqual(payment.status, 'paid')

    # ---------- pages
    def test_booking_page_shows_the_advance_then_the_rest(self):
        self.client.force_login(self.customer)
        page = self.client.get(reverse('booking-detail', args=[self.app.pk]))
        self.assertContains(page, reverse('booking-pay', args=[self.app.pk, 'advance']))
        self.assertContains(page, 'Pay 20% advance')
        payment = self.started()
        self.back(payment, self.valid(payment))
        self.client.force_login(self.customer)
        page = self.client.get(reverse('booking-detail', args=[self.app.pk]))
        self.assertNotContains(page, 'Pay 20% advance')
        self.assertContains(page, '20% advance')
        Application.objects.filter(pk=self.app.pk).update(status='completed')
        page = self.client.get(reverse('booking-detail', args=[self.app.pk]))
        self.assertContains(page, reverse('booking-pay', args=[self.app.pk, 'final']))
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('worker-dashboard')), 'Advance paid')

    def test_payments_are_read_only_in_admin(self):
        payment = self.started()
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get('/admin/jobs/payment/').status_code, 200)
        self.assertEqual(self.client.get(f'/admin/jobs/payment/{payment.pk}/change/').status_code, 200)
        self.assertEqual(self.client.get('/admin/jobs/payment/add/').status_code, 403)

