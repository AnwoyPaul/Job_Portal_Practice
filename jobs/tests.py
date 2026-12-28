import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Job, Userinfo

User = get_user_model()


def nid(name='nid.pdf'):
    return SimpleUploadedFile(name, b'%PDF-1.4 test', content_type='application/pdf')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class VerificationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.worker = User.objects.create_user('rahim_w', password='pw12345!', role='worker')
        cls.doc = Userinfo.objects.create(users=cls.worker, firstn='Rahim', add='Dhaka', nid_document=nid())
        cls.job = Job.objects.create(title='Fix tap', c_name='Self', description='d',
                                     location='Dhaka', salary=500, posted_by=cls.worker)

    def approve(self):
        self.doc.status = 'approved'
        self.doc.save()

    def test_badge_hidden_until_approved(self):
        for url in (reverse('job-list'), reverse('job-details', args=[self.job.pk]), reverse('home')):
            self.assertNotContains(self.client.get(url), 'class="verified"', msg_prefix=url)

    def test_badge_shows_after_approval_on_list_details_and_home(self):
        self.approve()
        for url in (reverse('job-list'), reverse('job-details', args=[self.job.pk]), reverse('home')):
            self.assertContains(self.client.get(url), 'class="verified"', msg_prefix=url)

    def test_rejected_worker_has_no_badge(self):
        self.doc.status = 'rejected'
        self.doc.save()
        self.assertNotContains(self.client.get(reverse('job-list')), 'class="verified"')

    def test_worker_without_details_is_not_verified_and_pages_still_work(self):
        other = User.objects.create_user('new_w', password='pw12345!', role='worker')
        Job.objects.create(title='Paint wall', c_name='Self', description='d', location='Dhaka',
                           salary=900, posted_by=other)
        self.assertFalse(other.is_verified)
        self.assertEqual(self.client.get(reverse('job-list')).status_code, 200)

    def test_list_does_not_run_a_query_per_card(self):
        for i in range(5):
            w = User.objects.create_user(f'w{i}', password='pw12345!', role='worker')
            Userinfo.objects.create(users=w, firstn='A', add='x', status='approved', nid_document=nid())
            Job.objects.create(title=f'Job {i}', c_name='Self', description='d', location='Dhaka',
                               salary=100, posted_by=w)
        with self.assertNumQueries(3):          # categories + services (with poster and verification) + their categories; 6 cards, no extra query
            self.client.get(reverse('job-list'))

    def test_profile_page_shows_each_status(self):
        self.client.force_login(self.worker)
        url = reverse('profile')
        self.assertContains(self.client.get(url), 'Pending review')
        self.doc.status, self.doc.reject_reason = 'rejected', 'NID is blurry'
        self.doc.save()
        page = self.client.get(url)
        self.assertContains(page, 'Rejected')
        self.assertContains(page, 'NID is blurry')
        self.approve()
        self.assertContains(self.client.get(url), 'class="verified"')

    def test_profile_page_before_any_details(self):
        other = User.objects.create_user('fresh_w', password='pw12345!', role='worker')
        self.client.force_login(other)
        self.assertContains(self.client.get(reverse('profile')), 'Not submitted yet')

    def test_worker_cannot_approve_himself_through_the_form(self):
        self.client.force_login(self.worker)
        self.client.post(reverse('my-profile'), {
            'firstn': 'Rahim', 'add': 'Dhaka', 'status': 'approved', 'reviewed_by': self.worker.pk})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')
        self.assertIsNone(self.doc.reviewed_by)

    def test_new_nid_file_sends_an_approved_worker_back_to_pending(self):
        self.approve()
        self.client.force_login(self.worker)
        response = self.client.post(reverse('my-profile'), {
            'firstn': 'Rahim', 'add': 'Dhaka', 'nid_document': nid('new.pdf')})
        self.assertEqual(response.status_code, 302)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_changing_only_the_address_keeps_an_approved_status(self):
        self.approve()
        self.client.force_login(self.worker)
        self.client.post(reverse('my-profile'), {'firstn': 'Rahim', 'add': 'Mirpur'})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.add, self.doc.status), ('Mirpur', 'approved'))

    def test_resubmitting_after_a_rejection_goes_back_to_pending(self):
        self.doc.status, self.doc.reject_reason = 'rejected', 'blurry'
        self.doc.save()
        self.client.force_login(self.worker)
        self.client.post(reverse('my-profile'), {
            'firstn': 'Rahim', 'add': 'Dhaka', 'nid_document': nid('again.pdf')})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.reject_reason), ('pending', ''))
        