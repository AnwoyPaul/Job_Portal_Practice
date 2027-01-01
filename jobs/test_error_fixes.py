from django.contrib.auth import get_user_model
from django.urls import reverse

from .models import Application, BookingReview, Job
from .test_booking_detail import Flow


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
