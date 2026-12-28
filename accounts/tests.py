from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()
PW = 'pw12345!x'
GENERIC = 'Please enter a correct username and password'


class SuspendedLoginTests(TestCase):
    """A suspended user is told why. A stranger learns nothing."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('rahim', password=PW, role='customer')

    def suspend(self, reason='Fake reviews'):
        self.user.is_active = False
        self.user.suspension_reason = reason
        self.user.save()

    def login(self, password=PW, username='rahim'):
        return self.client.post(reverse('login'), {'username': username, 'password': password})

    def test_active_user_logs_in(self):
        self.assertEqual(self.login().status_code, 302)

    def test_suspended_user_sees_the_message_and_the_reason(self):
        self.suspend()
        response = self.login()
        self.assertContains(response, 'Your account is suspended.')
        self.assertContains(response, 'Reason: Fake reviews')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_suspended_without_a_reason_has_no_empty_reason_text(self):
        self.suspend('')
        response = self.login()
        self.assertContains(response, 'Your account is suspended.')
        self.assertNotContains(response, 'Reason:')

    def test_wrong_password_never_says_suspended(self):
        self.suspend()
        response = self.login('wrong-password')
        self.assertNotContains(response, 'suspended')
        self.assertContains(response, GENERIC)

    def test_unknown_user_gets_the_normal_error(self):
        response = self.login(username='nobody')
        self.assertContains(response, GENERIC)

    def test_active_user_with_wrong_password_gets_the_normal_error(self):
        self.assertContains(self.login('wrong-password'), GENERIC)

    def test_user_suspended_while_logged_in_is_logged_out(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('cart')).status_code, 200)
        self.suspend()
        self.assertEqual(self.client.get(reverse('cart')).status_code, 302)

    def test_login_works_again_after_activation(self):
        self.suspend()
        self.user.is_active = True
        self.user.save()
        self.assertEqual(self.login().status_code, 302)
        