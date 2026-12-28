import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from core.models import AuditLog, Notification
from jobs.models import Userinfo
from panel.tests import PanelBase

User = get_user_model()


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class DocumentReviewTests(PanelBase):
    """Skill Reviewer approves or rejects a worker's documents in the panel."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.worker = User.objects.create_user('rahim_w', password='pw12345!', role='worker')
        cls.doc = Userinfo.objects.create(
            users=cls.worker, firstn='Rahim', lastn='Uddin', age=30, add='Dhaka',
            nid_document=SimpleUploadedFile('nid.pdf', b'%PDF-1.4 test', content_type='application/pdf'),
        )
        cls.review_url = reverse('panel:document_review', args=[cls.doc.pk])
        cls.detail_url = reverse('panel:document_detail', args=[cls.doc.pk])

    def test_new_document_starts_pending(self):
        self.assertEqual(self.doc.status, 'pending')
        self.assertFalse(self.worker.is_verified)

    def test_reviewer_approves(self):
        self.client.force_login(self.rev)
        response = self.client.post(self.review_url, {'action': 'approve'})
        self.assertRedirects(response, self.detail_url)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'approved')
        self.assertEqual(self.doc.reviewed_by, self.rev)
        self.assertIsNotNone(self.doc.reviewed_at)
        self.assertTrue(User.objects.get(pk=self.worker.pk).is_verified)
        note = Notification.objects.get(user=self.worker)
        self.assertEqual(note.type, 'verification')
        self.assertIn('Verified', note.message)
        self.assertTrue(AuditLog.objects.filter(action='document.approved', entity_id=self.doc.pk, actor=self.rev).exists())

    def test_reject_needs_a_reason(self):
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {'action': 'reject', 'reason': '   '})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')
        self.assertFalse(Notification.objects.filter(user=self.worker).exists())

    def test_reviewer_rejects_with_reason(self):
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {'action': 'reject', 'reason': 'NID picture is blurry'})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'rejected')
        self.assertEqual(self.doc.reject_reason, 'NID picture is blurry')
        self.assertFalse(User.objects.get(pk=self.worker.pk).is_verified)
        self.assertIn('blurry', Notification.objects.get(user=self.worker).message)
        self.assertTrue(AuditLog.objects.filter(action='document.rejected', details='NID picture is blurry').exists())

    def test_approve_after_reject_clears_the_reason(self):
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {'action': 'reject', 'reason': 'blurry'})
        self.client.post(self.review_url, {'action': 'approve'})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.reject_reason), ('approved', ''))

    def test_main_admin_can_review(self):
        self.client.force_login(self.boss)
        self.client.post(self.review_url, {'action': 'approve'})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'approved')

    def test_staff_without_review_permission_cannot(self):
        self.client.force_login(self.staff)
        response = self.client.post(self.review_url, {'action': 'approve'})
        self.assertEqual(response.status_code, 302)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_customer_and_anonymous_cannot(self):
        self.assertEqual(self.client.post(self.review_url, {'action': 'approve'}).status_code, 302)
        self.client.force_login(self.customer)
        self.client.post(self.review_url, {'action': 'approve'})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_review_url_is_post_only(self):
        self.client.force_login(self.rev)
        self.assertEqual(self.client.get(self.review_url).status_code, 405)

    def test_unknown_action_changes_nothing(self):
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {'action': 'delete-everything'})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_subadmin_cannot_review_a_superuser_document(self):
        Userinfo.objects.create(
            users=self.boss, firstn='Boss', add='x',
            nid_document=SimpleUploadedFile('b.pdf', b'x', content_type='application/pdf'))
        boss_doc = Userinfo.objects.get(users=self.boss)
        self.client.force_login(self.rev)
        url = reverse('panel:document_review', args=[boss_doc.pk])
        self.assertEqual(self.client.post(url, {'action': 'approve'}).status_code, 404)

    def test_buttons_show_only_for_people_with_the_permission(self):
        self.client.force_login(self.rev)
        self.assertContains(self.client.get(self.detail_url), self.review_url)
        self.client.force_login(self.staff)
        page = self.client.get(self.detail_url)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, self.review_url)

    def test_list_filter_by_status(self):
        other = User.objects.create_user('sumon_w', password='pw12345!', role='worker')
        Userinfo.objects.create(
            users=other, firstn='Sumon', add='y', status='approved',
            nid_document=SimpleUploadedFile('s.pdf', b'x', content_type='application/pdf'))
        self.client.force_login(self.rev)
        url = reverse('panel:document_list')
        pending = self.client.get(url, {'status': 'pending'})
        self.assertContains(pending, 'rahim_w')
        self.assertNotContains(pending, 'sumon_w')
        self.assertContains(self.client.get(url, {'status': 'approved'}), 'sumon_w')
        self.assertContains(self.client.get(url, {'status': 'nonsense'}), 'rahim_w')    # bad value ignored

    def test_dashboard_shows_the_pending_card(self):
        self.client.force_login(self.rev)
        self.assertContains(self.client.get(reverse('panel:dashboard')), 'Documents to review')

    def test_setup_roles_gives_review_only_to_the_reviewer_group(self):
        self.assertTrue(self.rev.has_perm('jobs.review_userinfo'))
        self.assertFalse(self.staff.has_perm('jobs.review_userinfo'))
        