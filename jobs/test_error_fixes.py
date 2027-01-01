from django.contrib.auth import get_user_model
from django.urls import reverse

from .models import Application, BookingReview, Job, Userinfo
from .test_booking_detail import Flow
from .tests import pdf


class ErrorFixTests(Flow):

    def test_hidden_service_in_the_cart_has_no_dead_link(self):
        item = Application.objects.create(job=self.tap, applicant=self.customer, status='cart', price=100)
        self.client.force_login(self.customer)
        details, book = reverse('job-details', args=[self.tap.pk]), reverse('booking', args=[item.pk])

        page = self.client.get(reverse('cart'))
        self.assertContains(page, details)
        self.assertContains(page, book)
        self.assertEqual(page.context['total_price'], 100)

        Job.objects.filter(pk=self.tap.pk).update(review_status='rejected')
        page = self.client.get(reverse('cart'))
        self.assertContains(page, 'Not available now')
        self.assertNotContains(page, details)
        self.assertNotContains(page, book)
        self.assertEqual(page.context['total_price'], 0)

        self.client.post(reverse('cart-remove', args=[item.pk]))
        self.assertFalse(Application.objects.filter(pk=item.pk).exists())

    def test_staff_cannot_reopen_an_old_booking_next_to_a_newer_one(self):
        old = Application.objects.create(job=self.tap, applicant=self.customer, status='cancelled', price=100)
        new = self.ask()
        self.client.force_login(get_user_model().objects.create_superuser('site_boss', 'site_boss@example.com', 'x'))
        address = reverse('panel:booking_status', args=[old.pk])

        for status in Application.ACTIVE:
            reply = self.client.post(address, {'status': status}, follow=True)
            self.assertContains(reply, 'already has a newer active booking')
            old.refresh_from_db()
            self.assertEqual(old.status, 'cancelled')

        self.client.post(address, {'status': 'completed'})       # not active, so still allowed
        old.refresh_from_db()
        self.assertEqual(old.status, 'completed')
        new.refresh_from_db()
        self.assertEqual(new.status, 'pending')


class ProfileReviewTests(Flow):

    def test_profile_shows_the_reviews_of_this_worker_only(self):
        url = reverse('worker-profile', args=[self.worker.pk])
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(url).context['rating']['total'], 0)
        self.assertContains(self.client.get(url), 'Customer reviews')

        pipe = self.job('Pipe', self.plumbing)
        other = self.job('Other', self.plumbing)
        Job.objects.filter(pk=other.pk).update(posted_by=self.customer)      # not this worker's service
        for job, stars, words in ((self.tap, 5, 'Very <b>clean</b> work'), (pipe, 4, 'Came on time'), (other, 1, 'Wrong person')):
            done = Application.objects.create(job=job, applicant=self.customer, status='completed', price=100)
            BookingReview.objects.create(application=done, rating=stars, comment=words)

        page = self.client.get(url)
        self.assertEqual(page.context['rating'], {'average': 4.5, 'total': 2})
        self.assertContains(page, 'Came on time')
        self.assertContains(page, 'Very &lt;b&gt;clean&lt;/b&gt; work')
        self.assertNotContains(page, 'Wrong person')


class EasierPagesTests(Flow):
    """Edit profile tabs, links on names and numbers, category boxes, the customer's dashboard."""

    def page(self, user, name, query='', args=()):
        self.client.force_login(user)
        return self.client.get(reverse(name, args=args) + query)

    def test_category_boxes_show_the_proved_ones_first(self):
        page = self.page(self.worker, 'job-create')
        self.assertContains(page, f'<span class="cat-name">{self.plumbing.name}</span><small class="cat-tag is-ok">Verified</small>')
        self.assertContains(page, '<small class="cat-tag">Needs a document</small>')
        self.assertEqual(page.context['form'].fields['categories'].queryset.first(), self.plumbing)

    def test_edit_profile_has_two_tabs_for_workers_only(self):
        for name in ('profileS', 'my-profile'):
            page = self.page(self.worker, name)
            self.assertContains(page, 'class="edit-tabs"')
            self.assertContains(page, reverse('my-profile'))
        self.assertNotContains(page, 'name="profile_picture"')       # one photo box, on the first tab
        self.assertNotContains(self.page(self.customer, 'profileS'), 'class="edit-tabs"')

    def test_identity_form_saves_and_keeps_an_old_photo(self):
        get_user_model().objects.filter(pk=self.worker.pk).update(first_name='Rahim')
        self.worker.refresh_from_db()
        Userinfo.objects.filter(users=self.worker).delete()
        self.assertContains(self.page(self.worker, 'my-profile'), 'value="Rahim"')
        data = {'firstn': 'Rahim', 'lastn': 'Mia', 'age': 30, 'add': 'Dhaka'}
        self.client.post(reverse('my-profile'), {**data, 'nid_document': pdf('nid.pdf')})
        info = Userinfo.objects.get(users=self.worker)
        Userinfo.objects.filter(pk=info.pk).update(profile_picture='profile_pictures/old.png')
        reply = self.client.post(reverse('my-profile'), {**data, 'age': 31}, follow=True)
        self.assertContains(reply, 'Profile saved.')
        info.refresh_from_db()
        self.assertEqual((info.age, info.profile_picture.name), (31, 'profile_pictures/old.png'))
        self.assertTrue(info.nid_document)
        self.assertContains(self.page(self.worker, 'my-profile'), 'Already uploaded')

    def test_numbers_and_names_are_links(self):
        app = self.ask()
        self.assertContains(self.page(self.customer, 'profileV'), reverse('my-applications') + '?show=pending')
        self.assertContains(self.page(self.worker, 'profileV'), reverse('worker-dashboard') + '#pending')
        profile = reverse('worker-profile', args=[self.worker.pk])
        self.assertContains(self.page(self.customer, 'my-applications'), profile)
        self.assertContains(self.page(self.customer, 'booking-detail', args=[app.pk]), profile)
        self.assertContains(self.page(self.customer, 'home'), '?show=overview')
        Application.objects.filter(pk=app.pk).update(status='cancelled')     # the profile may be closed then
        self.assertNotContains(self.page(self.customer, 'my-applications'), profile)

    def test_customer_dashboard(self):
        show = lambda: self.page(self.customer, 'my-applications', '?show=overview')
        self.assertContains(show(), 'Nothing is waiting for you.')
        app = self.ask()
        self.step(self.worker, app, 'confirm')
        page = show()
        self.assertEqual([x[3] for x in page.context['todo']], ['Pay'])
        self.assertEqual(page.context['next_jobs'], [app])
        self.assertContains(page, '20 to pay')
        Application.objects.create(job=self.job('Old', self.plumbing), applicant=self.customer, status='booked', price=50)
        self.assertEqual(len(show().context['next_jobs']), 2)                # one without a time does not break the sorting
        Application.objects.filter(job__title='Old').delete()
        self.step(self.worker, app, 'done')
        self.client.post(reverse('cash-received', args=[app.pk]))            # the rest
        page = show()
        self.assertEqual([x[3] for x in page.context['todo']], ['Rate'])
        self.assertEqual((page.context['spent'], page.context['next_jobs']), (100, []))
        BookingReview.objects.create(application=app, rating=5)
        self.assertEqual(show().context['todo'], [])
