from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse

from core.models import Notification
from jobs.test_booking_detail import Flow

from .models import ChatMessage
from .views import PER_MINUTE

User = get_user_model()


class ChatBase(Flow):

    def say(self, user, url, text='hello'):
        self.client.force_login(user)
        return self.client.post(url + '?part=1', {'text': text})

    def look(self, user, url):
        self.client.force_login(user)
        return self.client.get(url)


class BookingChatTests(ChatBase):

    def setUp(self):
        super().setUp()
        self.app = self.ask()
        self.url = reverse('booking-chat', args=[self.app.pk])

    def test_not_open_for_a_service_in_the_cart(self):
        self.app.status = 'cart'
        self.app.save()
        self.assertEqual(self.say(self.customer, self.url).status_code, 404)

    def test_a_cancelled_request_can_only_be_read(self):
        self.say(self.customer, self.url, 'old message')
        self.step(self.worker, self.app, 'decline')
        for person in (self.customer, self.worker):
            self.assertEqual(self.say(person, self.url).status_code, 400)
            self.assertContains(self.look(person, self.url), 'old message')

    def test_open_while_the_request_is_pending(self):
        self.assertEqual(self.app.status, 'pending')
        self.assertContains(self.look(self.customer, reverse('booking-detail', args=[self.app.pk])), self.url)
        self.assertContains(self.look(self.worker, reverse('worker-dashboard')), self.url)
        self.assertContains(self.say(self.customer, self.url, 'Come at 5 <b>pm</b>'), 'Come at 5 &lt;b&gt;pm&lt;/b&gt;')
        page = self.look(self.worker, reverse('worker-dashboard'))
        self.assertContains(page, 'desk-new')                      # "New" until the worker reads it
        self.assertNotContains(page, '01700000000')                # the phone number stays hidden until he confirms
        self.assertContains(self.look(self.worker, self.url), 'Come at 5')
        self.assertNotContains(self.look(self.worker, reverse('worker-dashboard')), 'desk-new')
        self.assertEqual(self.say(self.worker, self.url, 'OK').status_code, 200)

    def test_nobody_else_can_open_it(self):
        self.step(self.worker, self.app, 'confirm')
        stranger = User.objects.create_user('stranger', password='x', role='customer')
        for person in (stranger, self.boss):                       # not even the admin
            self.assertEqual(self.look(person, self.url).status_code, 404)
            self.assertEqual(self.say(person, self.url).status_code, 404)
        self.client.logout()
        self.assertIn('login', self.client.get(self.url).url)

    def test_closes_when_the_work_is_done_but_can_be_read(self):
        self.step(self.worker, self.app, 'confirm')
        self.say(self.customer, self.url, 'old message')
        self.step(self.worker, self.app, 'done')
        for person in (self.customer, self.worker):
            self.assertEqual(self.say(person, self.url).status_code, 400)
            page = self.look(person, self.url)
            self.assertContains(page, 'old message')
            self.assertContains(page, 'data-open="no"')
            self.assertContains(page, reverse('support-chat'))
        self.assertEqual(ChatMessage.objects.count(), 1)

    def test_one_notification_for_each_chat_and_reading_clears_it(self):
        self.step(self.worker, self.app, 'confirm')
        self.say(self.customer, self.url)
        self.say(self.customer, self.url)
        note = Notification.objects.get(user=self.worker, type='chat')
        self.assertIsNone(note.read_at)
        self.look(self.worker, self.url)
        note.refresh_from_db()
        self.assertIsNotNone(note.read_at)

    def test_empty_long_and_too_many_messages(self):
        self.step(self.worker, self.app, 'confirm')
        self.assertEqual(self.say(self.customer, self.url, '   ').status_code, 400)
        self.say(self.customer, self.url, 'x' * 5000)
        self.assertEqual(len(ChatMessage.objects.get().text), ChatMessage.MAX_LENGTH)
        for _ in range(PER_MINUTE - 1):
            self.assertEqual(self.say(self.customer, self.url).status_code, 200)
        self.assertEqual(self.say(self.customer, self.url).status_code, 400)

    def test_works_without_javascript(self):
        self.step(self.worker, self.app, 'confirm')
        self.client.force_login(self.customer)
        self.assertRedirects(self.client.post(self.url, {'text': 'plain form'}), self.url)
        self.assertTrue(ChatMessage.objects.filter(text='plain form').exists())


class SupportChatTests(ChatBase):

    def setUp(self):
        super().setUp()
        self.helper = User.objects.create_user('helper', password='x', role='staff', is_staff=True)
        self.helper.groups.add(Group.objects.get(name='Staff'))
        self.mine = reverse('support-chat')
        self.inbox = reverse('panel:support_list')

    def staff_url(self, person):
        return reverse('panel:support_chat', args=[person.pk])

    def test_customer_and_worker_talk_with_staff(self):
        for person in (self.customer, self.worker):
            self.say(person, self.mine, f'help {person.username}')
            self.assertTrue(Notification.objects.filter(user=self.helper, link=self.staff_url(person)).exists())
            page = self.look(self.helper, self.inbox)
            self.assertContains(page, 'Waiting for an answer')
            self.assertContains(self.say(self.helper, self.staff_url(person), 'We will check'), f'help {person.username}')
            self.assertNotContains(self.look(self.helper, self.inbox), 'Waiting for an answer')
            page = self.look(person, self.mine)
            self.assertContains(page, 'We will check')
            self.assertContains(page, 'Support &middot;')
            self.assertNotContains(page, 'helper')                 # the staff name stays private
        self.assertNotContains(self.look(self.customer, self.mine), f'help {self.worker.username}')

    def test_waiting_chats_come_first(self):
        self.say(self.customer, self.mine)
        self.say(self.worker, self.mine)
        self.say(self.helper, self.staff_url(self.worker))
        people = self.look(self.helper, self.inbox).context['people']
        self.assertEqual(list(people), [self.customer, self.worker])
        self.assertContains(self.look(self.helper, reverse('panel:dashboard')), 'Support chats waiting')

    def test_only_staff_can_open_the_inbox(self):
        self.say(self.customer, self.mine, 'secret')
        for person in (self.rev, self.worker, self.customer):      # the Skill Reviewer has no support permission
            self.assertEqual(self.look(person, self.inbox).status_code, 302)
            self.assertEqual(self.look(person, self.staff_url(self.customer)).status_code, 302)
            self.assertEqual(self.say(person, self.staff_url(self.customer)).status_code, 302)
        self.assertEqual(ChatMessage.objects.count(), 1)
        self.assertFalse(Notification.objects.filter(user=self.rev, type='chat').exists())
        self.assertEqual(self.look(self.boss, self.staff_url(self.customer)).status_code, 200)
