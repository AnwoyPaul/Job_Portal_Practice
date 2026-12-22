from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from core.models import AuditLog

User = get_user_model()


class PanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.core.management import call_command
        call_command('setup_roles')                      # creates the Staff and Skill Reviewer groups
        cls.boss = User.objects.create_superuser('boss', 'b@x.com', 'pw12345!', role='admin')
        cls.staff = User.objects.create_user('staff1', password='pw12345!', role='staff', is_staff=True)
        cls.staff.groups.add(Group.objects.get(name='Staff'))
        cls.rev = User.objects.create_user('rev1', password='pw12345!', role='reviewer', is_staff=True)
        cls.rev.groups.add(Group.objects.get(name='Skill Reviewer'))
        cls.customer = User.objects.create_user('cust1', password='pw12345!', role='customer')

    def test_anonymous_goes_to_login(self):
        response = self.client.get(reverse('panel:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response.url)

    def test_customer_cannot_open_panel(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse('panel:user_list')).status_code, 302)

    def test_staff_login_lands_on_panel(self):
        response = self.client.post(reverse('login'), {'username': 'staff1', 'password': 'pw12345!'}, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse('panel:dashboard'))

    def test_staff_does_not_see_main_admin(self):
        self.client.force_login(self.staff)
        self.assertNotContains(self.client.get(reverse('panel:user_list')), 'boss')
        self.assertEqual(self.client.get(reverse('panel:user_detail', args=[self.boss.pk])).status_code, 404)

    def test_search_and_role_filter(self):
        self.client.force_login(self.boss)
        response = self.client.get(reverse('panel:user_list'), {'q': 'cust', 'role': 'customer'})
        self.assertContains(response, 'cust1')
        self.assertNotContains(response, 'staff1')

    def test_staff_can_suspend_and_activate_and_it_is_logged(self):
        self.client.force_login(self.staff)
        url = reverse('panel:user_status', args=[self.customer.pk])
        self.client.post(url, {'action': 'suspend', 'reason': 'spam'})
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_active)
        self.assertEqual(AuditLog.objects.filter(action='user.suspended').count(), 1)
        self.client.post(url, {'action': 'activate'})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

    def test_cannot_suspend_self_or_main_admin(self):
        self.client.force_login(self.staff)
        self.client.post(reverse('panel:user_status', args=[self.staff.pk]), {'action': 'suspend'})
        self.client.post(reverse('panel:user_status', args=[self.boss.pk]), {'action': 'suspend'})
        self.staff.refresh_from_db(); self.boss.refresh_from_db()
        self.assertTrue(self.staff.is_active and self.boss.is_active)

    def test_reviewer_cannot_suspend(self):
        self.client.force_login(self.rev)
        self.client.post(reverse('panel:user_status', args=[self.customer.pk]), {'action': 'suspend'})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

    def test_status_view_is_post_only(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('panel:user_status', args=[self.customer.pk])).status_code, 405)

    def test_no_open_redirect(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse('panel:user_status', args=[self.customer.pk]),
                                    {'action': 'suspend', 'next': 'https://evil.example/'})
        self.assertEqual(response.url, reverse('panel:user_list'))
        