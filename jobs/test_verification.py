"""Per-category verification, private NID, reviewer notifications and the worker profile."""
import importlib
import io
import tempfile
from pathlib import Path
from unittest import mock

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.storage import FileSystemStorage
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Notification

from .models import Application, Category, Job, SkillDocument, SkillReview, Userinfo
from .tests import PW, PrivateFilesMixin, pdf, skill_data, verify

User = get_user_model()
TICKS = {name: 'on' for name in SkillReview.CHECKS}        # the reviewer's whole checklist


class Base(PrivateFilesMixin, TestCase):

    @classmethod
    def setUpTestData(cls):
        call_command('setup_roles', stdout=io.StringIO())
        cls.boss = User.objects.create_superuser('boss', 'b@x.com', PW, role='admin')
        cls.rev = User.objects.create_user('rev', password=PW, role='reviewer', is_staff=True)
        cls.rev.groups.add(Group.objects.get(name='Skill Reviewer'))
        cls.staff = User.objects.create_user('stf', password=PW, role='staff', is_staff=True)
        cls.worker = User.objects.create_user('rahim', password=PW, role='worker')
        cls.customer = User.objects.create_user('karim', password=PW, role='customer')
        cls.plumbing = Category.objects.create(name='Plumb T', slug='plumb-t')
        cls.electric = Category.objects.create(name='Elec T', slug='elec-t')

    def job(self, title, *categories):
        job = Job.objects.create(title=title, description='d', location='Dhaka',
                                 salary=100, posted_by=self.worker)
        job.categories.set(categories)
        return job

    def post(self, *categories):
        return self.client.post(reverse('job-create'), {
            'title': 'New', 'c_name': '', 'location': 'Dhaka', 'salary': '10',
            'description': 'd', 'categories': [c.pk for c in categories]})


class PostingTests(Base):

    def test_unverified_worker_cannot_post(self):
        self.client.force_login(self.worker)
        self.assertRedirects(self.client.get(reverse('job-create')), reverse('skill-list'))
        self.assertRedirects(self.post(self.plumbing), reverse('skill-list'))
        self.assertFalse(Job.objects.exists())

    def test_any_category_can_be_posted_but_unverified_ones_stay_hidden(self):
        verify(self.worker, self.plumbing)
        self.client.force_login(self.worker)
        for chosen in ([self.electric], [self.plumbing, self.electric], [self.plumbing]):
            self.assertEqual(self.post(*chosen).status_code, 302)
        Job.objects.update(review_status='approved')            # even an approved service stays hidden
        shown = Job.objects.public()
        self.assertEqual([list(job.categories.all()) for job in shown], [[self.plumbing]])
        verify(self.worker, self.electric)                      # the missing document is approved
        self.assertEqual(Job.objects.public().count(), 3)

    def test_badge_and_visibility_are_per_category(self):
        verify(self.worker, self.plumbing)
        tap = self.job('Tap', self.plumbing)
        wire = self.job('Wire', self.electric)
        both = self.job('Both', self.plumbing, self.electric)
        self.assertEqual(list(Job.objects.visible()), [tap])
        self.assertTrue(tap.is_verified)
        self.assertFalse(wire.is_verified)
        self.assertFalse(both.is_verified)
        self.client.force_login(self.customer)
        for hidden in (wire, both):
            self.assertEqual(self.client.post(reverse('job-apply', args=[hidden.pk])).status_code, 404)
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('myjobs')), 'Hidden from customers', count=2)


class NidTests(Base):

    def setUp(self):
        field = Userinfo._meta.get_field('nid_document')
        patcher = mock.patch.object(field, 'storage', FileSystemStorage(location=tempfile.mkdtemp()))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.info = Userinfo.objects.create(users=self.worker, firstn='R', add='a', nid_document=pdf('nid.pdf'))
        self.url = reverse('nid-file', args=[self.info.pk])

    def test_who_can_open_the_nid(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        for user in (self.worker, self.rev, self.boss):
            self.client.force_login(user)
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            b"".join(response.streaming_content)

    def test_pages_use_the_private_link(self):
        self.client.force_login(self.boss)
        for url in (reverse('panel:document_detail', args=[self.info.pk]),
                    reverse('panel:user_detail', args=[self.worker.pk]),
                    f'/admin/jobs/userinfo/{self.info.pk}/change/'):
            page = self.client.get(url)
            self.assertContains(page, self.url)
            self.assertNotContains(page, '/media/nid_documents')

    def test_profile_form_is_a_form_again(self):
        self.client.force_login(self.worker)
        self.assertContains(self.client.get(reverse('my-profile')), 'name="nid_document"')


class MigrationMoveTests(TestCase):

    def test_moves_every_nid_file_and_never_overwrites(self):
        move = importlib.import_module('jobs.migrations.0016_private_nid_documents').move
        public, private = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        for root in (public, private):
            (root / 'nid_documents').mkdir()
        (public / 'nid_documents/a.pdf').write_text('a')
        (public / 'nid_documents/b.pdf').write_text('new')
        (private / 'nid_documents/b.pdf').write_text('kept')
        move(public, private)
        self.assertEqual((private / 'nid_documents/a.pdf').read_text(), 'a')
        self.assertFalse((public / 'nid_documents/a.pdf').exists())
        self.assertEqual((private / 'nid_documents/b.pdf').read_text(), 'kept')


class NotifyAndProfileTests(Base):

    def test_reviewer_and_admin_are_told_about_a_new_document(self):
        self.client.force_login(self.worker)
        self.client.post(reverse('skill-add'), skill_data({
            'title': 'Cert', 'category': self.plumbing.pk, 'details': '', 'document': pdf()}))
        told = set(Notification.objects.values_list('user__username', flat=True))
        self.assertEqual(told, {'boss', 'rev'})
        doc = SkillDocument.objects.get()
        self.assertEqual(Notification.objects.first().link, reverse('panel:skill_detail', args=[doc.pk]))

    def test_approving_an_old_document_needs_a_category(self):
        doc = SkillDocument.objects.create(worker=self.worker, title='Old', document=pdf())
        self.client.force_login(self.rev)
        url = reverse('panel:skill_review', args=[doc.pk])
        self.client.post(url, {**TICKS, 'action': 'approve'})
        doc.refresh_from_db()
        self.assertEqual(doc.status, 'pending')
        self.client.post(url, {**TICKS, 'action': 'approve', 'category': self.plumbing.pk})
        doc.refresh_from_db()
        self.assertEqual((doc.status, doc.category), ('approved', self.plumbing))

    def test_customer_sees_profile_and_approved_documents_only(self):
        good = SkillDocument.objects.create(worker=self.worker, title='Good cert', category=self.plumbing,
                                            status='approved', document=pdf())
        secret = SkillDocument.objects.create(worker=self.worker, title='Secret paper', category=self.plumbing,
                                              document=pdf())
        Userinfo.objects.create(users=self.worker, firstn='Rahim', add='HOME ADDRESS', nid_document='x.pdf')
        job = self.job('Tap', self.plumbing)
        profile = reverse('worker-profile', args=[self.worker.pk])
        good_url = reverse('skill-file', args=[good.pk])

        # logged out: no profile, no file
        self.assertEqual(self.client.get(profile).status_code, 302)
        self.assertEqual(self.client.get(good_url).status_code, 302)

        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse('job-details', args=[job.pk])), profile)
        page = self.client.get(profile)
        self.assertContains(page, 'Good cert')
        for hidden in ('Secret paper', 'HOME ADDRESS', 'nid'):
            self.assertNotContains(page, hidden)
        response = self.client.get(good_url)
        self.assertEqual(response.status_code, 200)
        b"".join(response.streaming_content)
        self.assertEqual(self.client.get(reverse('skill-file', args=[secret.pk])).status_code, 404)

    def test_booked_customer_keeps_access_after_the_service_is_hidden(self):
        job = self.job('Tap', self.plumbing)          # no approval: hidden
        Application.objects.create(job=job, applicant=self.customer, status='booked')
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse('job-details', args=[job.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('worker-profile', args=[self.worker.pk])).status_code, 200)
        

