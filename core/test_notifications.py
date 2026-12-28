from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from core.models import Notification
from jobs.models import Application, DeliveryAddress, Job

User = get_user_model()


class NotificationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.worker = User.objects.create_user('rahim_w', password='pw12345!', role='worker')
        cls.customer = User.objects.create_user('karim_c', password='pw12345!', role='customer')
        cls.other = User.objects.create_user('other_c', password='pw12345!', role='customer')
        cls.job = Job.objects.create(title='Room cleaning', c_name='Self', description='d',
                                     location='Dhaka', salary=500, posted_by=cls.worker)
        DeliveryAddress.objects.create(
            user=cls.customer, full_name='Karim', phone='01700000000', building='1', colony='c',
            region='Dhaka', city='Dhaka', area='Uttara', address='House 1')

    # ---- the helper
    def test_send_creates_an_unread_notification(self):
        note = Notification.send(self.worker, 'booking', 'Hello', '/jobs/myjob/')
        self.assertEqual((note.user, note.type, note.message, note.link), (self.worker, 'booking', 'Hello', '/jobs/myjob/'))
        self.assertIsNone(note.read_at)

    # ---- booking tells both people
    def book(self, option_label='', price=None):
        app = Application.objects.create(job=self.job, applicant=self.customer,
                                         option_label=option_label, price=price)
        self.client.force_login(self.customer)
        self.client.post(reverse('booking', args=[app.pk]), {'action': 'book'})
        return app

    def test_booking_notifies_the_worker_and_confirms_to_the_customer(self):
        app = self.book()
        to_worker = Notification.objects.get(user=self.worker)
        self.assertEqual(to_worker.type, 'booking')
        self.assertIn('karim_c', to_worker.message)
        self.assertIn('Room cleaning', to_worker.message)
        self.assertIn('500', to_worker.message)
        self.assertEqual(to_worker.link, reverse('job-applicants', args=[self.job.pk]))
        to_customer = Notification.objects.get(user=self.customer)
        self.assertIn('confirmed', to_customer.message)
        self.assertEqual(to_customer.link, reverse('my-applications'))
        self.assertFalse(Notification.objects.filter(user=self.other).exists())

    def test_booking_message_has_the_chosen_option_and_its_price(self):
        self.book('1500 sq ft', 300)
        message = Notification.objects.get(user=self.worker).message
        self.assertIn('1500 sq ft', message)
        self.assertIn('300', message)

    def test_booking_page_without_pressing_book_sends_nothing(self):
        app = Application.objects.create(job=self.job, applicant=self.customer)
        self.client.force_login(self.customer)
        self.client.get(reverse('booking', args=[app.pk]))
        self.assertEqual(Notification.objects.count(), 0)

    # ---- the bell
    def test_bell_shows_the_unread_number(self):
        Notification.send(self.worker, 'booking', 'one')
        Notification.send(self.worker, 'booking', 'two')
        Notification.send(self.other, 'booking', 'not mine')
        self.client.force_login(self.worker)
        page = self.client.get(reverse('job-list'))
        self.assertContains(page, 'class="bell-count">2<')
        self.assertContains(page, '2 unread')

    def test_bell_has_no_number_when_everything_is_read(self):
        self.client.force_login(self.worker)
        page = self.client.get(reverse('job-list'))
        self.assertContains(page, 'class="nav-link bell"')
        self.assertNotContains(page, 'bell-count')

    def test_logged_out_visitor_has_no_bell(self):
        self.assertNotContains(self.client.get(reverse('job-list')), 'nav-link bell')

    # ---- the page
    def test_page_needs_login(self):
        response = self.client.get(reverse('notifications'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response.url)

    def test_page_lists_only_my_notifications_newest_first(self):
        Notification.send(self.worker, 'booking', 'older one')
        Notification.send(self.worker, 'booking', 'newer one')
        Notification.send(self.other, 'booking', 'secret of another user')
        self.client.force_login(self.worker)
        page = self.client.get(reverse('notifications'))
        self.assertNotContains(page, 'secret of another user')
        text = page.content.decode()
        self.assertLess(text.index('newer one'), text.index('older one'))

    def test_empty_page_has_a_friendly_message(self):
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('notifications')), 'Nothing yet')

    def test_page_is_paged(self):
        for i in range(20):
            Notification.send(self.worker, 'booking', f'note {i}')
        self.client.force_login(self.worker)
        page = self.client.get(reverse('notifications'))
        self.assertContains(page, 'Page 1 of 2')
        self.assertEqual(len(page.context['notifications']), 15)

    # ---- open one
    def test_open_marks_read_and_goes_to_the_link(self):
        note = Notification.send(self.worker, 'booking', 'x', reverse('myjobs'))
        self.client.force_login(self.worker)
        response = self.client.get(reverse('notification-open', args=[note.pk]))
        self.assertRedirects(response, reverse('myjobs'), fetch_redirect_response=False)
        note.refresh_from_db()
        self.assertIsNotNone(note.read_at)

    def test_open_someone_elses_notification_is_404(self):
        note = Notification.send(self.other, 'booking', 'x')
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get(reverse('notification-open', args=[note.pk])).status_code, 404)
        note.refresh_from_db()
        self.assertIsNone(note.read_at)

    def test_open_never_leaves_our_site(self):
        for bad in ('https://evil.example/steal', '//evil.example', 'javascript:alert(1)'):
            note = Notification.send(self.worker, 'booking', 'x', bad)
            self.client.force_login(self.worker)
            response = self.client.get(reverse('notification-open', args=[note.pk]))
            self.assertRedirects(response, reverse('notifications'), fetch_redirect_response=False, msg_prefix=bad)

    def test_open_without_link_goes_back_to_the_list(self):
        note = Notification.send(self.worker, 'booking', 'x')
        self.client.force_login(self.worker)
        response = self.client.get(reverse('notification-open', args=[note.pk]))
        self.assertRedirects(response, reverse('notifications'), fetch_redirect_response=False)

    # ---- mark all
    def test_mark_all_read_only_touches_my_rows(self):
        mine = Notification.send(self.worker, 'booking', 'mine')
        theirs = Notification.send(self.other, 'booking', 'theirs')
        self.client.force_login(self.worker)
        self.client.post(reverse('notifications-read-all'))
        mine.refresh_from_db(); theirs.refresh_from_db()
        self.assertIsNotNone(mine.read_at)
        self.assertIsNone(theirs.read_at)

    def test_mark_all_read_is_post_only(self):
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get(reverse('notifications-read-all')).status_code, 405)

    # ---- other features use the same helper
    def test_panel_booking_status_change_tells_the_customer(self):
        call_command('setup_roles')
        staff = User.objects.create_user('staff1', password='pw12345!', role='staff', is_staff=True)
        staff.groups.add(Group.objects.get(name='Staff'))
        staff.user_permissions.add(Permission.objects.get(codename='change_application'))   # Staff group has only 'view' on bookings
        app = Application.objects.create(job=self.job, applicant=self.customer)
        self.client.force_login(staff)
        self.client.post(reverse('panel:booking_status', args=[app.pk]), {'status': 'booked'})
        note = Notification.objects.get(user=self.customer)
        self.assertIn('Booked', note.message)