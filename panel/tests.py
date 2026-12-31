import io
import tempfile

from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import AuditLog, Notification
from jobs.models import Category, SkillDocument, SkillReview
from jobs.tests import PrivateFilesMixin, pdf

User = get_user_model()
TICKS = {name: 'on' for name in SkillReview.CHECKS}        # the whole checklist


class PanelBase(TestCase):
    """Shared users: boss (main admin), staff1 (Staff), rev1 (Skill Reviewer), cust1 (customer)."""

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


class PanelTests(PanelBase):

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


class UserManageTests(PanelBase):
    """Create, edit, password and delete. Reuses the same users from PanelTests."""

    def test_main_admin_creates_reviewer_and_role_rule_applies(self):
        self.client.force_login(self.boss)
        response = self.client.post(reverse('panel:user_create'), {
            'username': 'newrev', 'first_name': 'N', 'last_name': 'R', 'email': 'n@x.com', 'role': 'reviewer',
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99'})
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username='newrev')
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name='Skill Reviewer').exists())
        self.assertEqual(AuditLog.objects.filter(action='user.created').count(), 1)

    def test_staff_cannot_create_a_reviewer(self):
        self.client.force_login(self.staff)
        self.client.post(reverse('panel:user_create'), {
            'username': 'sneaky', 'role': 'reviewer',
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99'})
        self.assertFalse(User.objects.filter(username='sneaky').exists())

    def test_reviewer_cannot_open_create_form(self):
        self.client.force_login(self.rev)
        self.assertEqual(self.client.get(reverse('panel:user_create')).status_code, 302)

    def test_staff_edit_changes_name_but_not_role(self):
        self.client.force_login(self.staff)
        url = reverse('panel:user_edit', args=[self.customer.pk])
        self.client.post(url, {'first_name': 'Changed', 'last_name': '', 'email': 'c@x.com',
                               'is_active': 'on', 'suspension_reason': '', 'role': 'admin'})
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.first_name, 'Changed')
        self.assertEqual(self.customer.role, 'customer')          # the role field is not even in the form
        self.assertFalse(self.customer.is_superuser)

    def test_main_admin_changes_role_and_groups_follow(self):
        self.client.force_login(self.boss)
        self.client.post(reverse('panel:user_edit', args=[self.customer.pk]), {
            'first_name': '', 'last_name': '', 'email': '', 'role': 'staff', 'is_active': 'on', 'suspension_reason': ''})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_staff)
        self.assertTrue(self.customer.groups.filter(name='Staff').exists())

    def test_only_main_admin_sets_password(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('panel:user_password', args=[self.customer.pk])).status_code, 302)
        self.client.force_login(self.boss)
        self.client.post(reverse('panel:user_password', args=[self.customer.pk]),
                         {'new_password1': 'N3w-secret-pass', 'new_password2': 'N3w-secret-pass'})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password('N3w-secret-pass'))

    def test_delete_needs_confirm_page_and_permission(self):
        self.client.force_login(self.boss)
        url = reverse('panel:user_delete', args=[self.customer.pk])
        self.assertContains(self.client.get(url), 'Yes, delete')
        self.client.post(url)
        self.assertFalse(User.objects.filter(pk=self.customer.pk).exists())
        self.assertEqual(AuditLog.objects.filter(action='user.deleted').count(), 1)

    def test_staff_without_delete_permission_cannot_delete(self):
        self.client.force_login(self.staff)
        self.client.post(reverse('panel:user_delete', args=[self.customer.pk]))
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())

    def test_cannot_delete_self_or_main_admin(self):
        self.client.force_login(self.boss)
        self.client.post(reverse('panel:user_delete', args=[self.boss.pk]))
        self.assertTrue(User.objects.filter(pk=self.boss.pk).exists())


class ModuleTests(PanelBase):
    """Services, categories, bookings, addresses, documents, profiles, notifications, activity log."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from jobs.models import Application, Category, DeliveryAddress, Job
        from core.models import Notification
        cls.cat, _ = Category.objects.get_or_create(slug='plumbing', defaults={'name': 'Plumbing'})
        cls.job = Job.objects.create(title='Fix tap', description='d', location='Dhaka',
                                     salary=500, posted_by=cls.customer)
        cls.job.categories.add(cls.cat)
        cls.booking = Application.objects.create(job=cls.job, applicant=cls.customer)
        DeliveryAddress.objects.create(user=cls.customer, full_name='Cust One', phone='017', building='b',
                                       colony='c', region='Dhaka', city='Dhaka', area='Mirpur', address='road 1')
        Notification.objects.create(user=cls.customer, type='booking', message='Booked')

    def test_every_list_page_opens_for_main_admin(self):
        self.client.force_login(self.boss)
        for name in ('service_list', 'category_list', 'booking_list', 'address_list', 'document_list',
                     'profile_list', 'notification_list', 'activity_list'):
            self.assertEqual(self.client.get(reverse('panel:' + name)).status_code, 200, name)

    def test_service_search_and_category_filter(self):
        self.client.force_login(self.boss)
        url = reverse('panel:service_list')
        self.assertContains(self.client.get(url, {'q': 'tap'}), 'Fix tap')
        self.assertNotContains(self.client.get(url, {'q': 'nothing-like-this'}), 'Fix tap')
        self.assertContains(self.client.get(url, {'category': 'plumbing'}), 'Fix tap')

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_staff_adds_a_service_picture_and_it_shows_in_the_panel(self):
        buffer = io.BytesIO()
        Image.new('RGB', (40, 30), 'steelblue').save(buffer, 'PNG')
        picture = SimpleUploadedFile('tap.png', buffer.getvalue(), content_type='image/png')
        self.client.force_login(self.staff)
        edit = reverse('panel:service_edit', args=[self.job.pk])
        self.assertContains(self.client.get(edit), 'enctype="multipart/form-data"')
        data = {'title': 'Fix tap', 'categories': [self.cat.pk], 'c_name': 'Self', 'location': 'Dhaka',
                'salary': '500', 'description': 'd', 'image': picture}
        self.assertEqual(self.client.post(edit, data).status_code, 302)
        self.job.refresh_from_db()
        self.assertTrue(self.job.image.name.startswith('service_pictures/'))
        self.assertContains(self.client.get(reverse('panel:service_list')), self.job.image.url)
        self.assertContains(self.client.get(reverse('panel:service_detail', args=[self.job.pk])), self.job.image.url)

    def test_staff_edits_and_deletes_service_and_it_is_logged(self):
        self.client.force_login(self.staff)
        edit = reverse('panel:service_edit', args=[self.job.pk])
        self.assertEqual(self.client.get(edit).status_code, 200)
        data = {'title': 'Fix tap NEW', 'categories': [self.cat.pk], 'c_name': 'Self', 'location': 'Dhaka',
                'salary': '600', 'description': 'd'}
        self.assertEqual(self.client.post(edit, data).status_code, 302)
        self.job.refresh_from_db()
        self.assertEqual(self.job.title, 'Fix tap NEW')
        self.assertTrue(AuditLog.objects.filter(action='service.updated').exists())
        self.client.post(reverse('panel:service_delete', args=[self.job.pk]))
        self.assertTrue(AuditLog.objects.filter(action='service.deleted').exists())

    def test_reviewer_cannot_edit_or_delete_service(self):
        self.client.force_login(self.rev)
        self.assertEqual(self.client.get(reverse('panel:service_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('panel:service_edit', args=[self.job.pk])).status_code, 302)
        self.client.post(reverse('panel:service_delete', args=[self.job.pk]))
        from jobs.models import Job
        self.assertTrue(Job.objects.filter(pk=self.job.pk).exists())

    def test_category_create_makes_slug_and_staff_cannot_create(self):
        self.client.force_login(self.boss)
        self.client.post(reverse('panel:category_create'), {'name': 'Home Cleaning', 'is_active': 'on'})
        from jobs.models import Category
        self.assertTrue(Category.objects.filter(slug='home-cleaning').exists())
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('panel:category_create')).status_code, 302)

    def test_booking_status_is_post_only_and_changes(self):
        self.client.force_login(self.boss)
        url = reverse('panel:booking_status', args=[self.booking.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url, {'status': 'booked'})
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'booked')
        self.client.post(url, {'status': 'hacked'})
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'booked')

    def test_staff_sees_bookings_but_cannot_change_them(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('panel:booking_list')).status_code, 200)
        self.client.post(reverse('panel:booking_status', args=[self.booking.pk]), {'status': 'booked'})
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'cart')

    def test_address_detail_and_activity_log_permissions(self):
        self.client.force_login(self.staff)
        from jobs.models import DeliveryAddress
        a = DeliveryAddress.objects.get()
        self.assertEqual(self.client.get(reverse('panel:address_detail', args=[a.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('panel:activity_list')).status_code, 302)   # Staff has no auditlog permission
        self.client.force_login(self.rev)
        self.assertEqual(self.client.get(reverse('panel:address_list')).status_code, 302)    # reviewer has no address permission


class SkillReviewTests(PrivateFilesMixin, PanelBase):
    """Skill Reviewer approves or rejects ONE skill document in the panel."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.worker = User.objects.create_user('rahim_w', password='pw12345!', role='worker')
        cls.doc = SkillDocument.objects.create(
            worker=cls.worker, title='Electrician certificate', category=Category.objects.first(),
            document=pdf())
        cls.review_url = reverse('panel:skill_review', args=[cls.doc.pk])
        cls.detail_url = reverse('panel:skill_detail', args=[cls.doc.pk])

    def test_reviewer_approves(self):
        self.client.force_login(self.rev)
        response = self.client.post(self.review_url, {**TICKS, 'action': 'approve'})
        self.assertRedirects(response, self.detail_url)
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.reviewed_by), ('approved', self.rev))
        self.assertIsNotNone(self.doc.reviewed_at)
        self.assertTrue(User.objects.get(pk=self.worker.pk).is_verified)
        note = Notification.objects.get(user=self.worker)
        self.assertEqual(note.type, 'verification')
        self.assertIn('Electrician certificate', note.message)
        self.assertEqual(note.link, reverse('skill-list'))
        self.assertTrue(AuditLog.objects.filter(action='skill.approved', entity='SkillDocument',
                                                entity_id=self.doc.pk, actor=self.rev).exists())

    def test_reject_needs_a_reason(self):
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {'action': 'reject', 'reason': '   '})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')
        self.assertFalse(Notification.objects.filter(user=self.worker).exists())

    def test_reviewer_rejects_with_reason(self):
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {'action': 'reject', 'reason': 'Not readable'})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.reject_reason), ('rejected', 'Not readable'))
        self.assertFalse(User.objects.get(pk=self.worker.pk).is_verified)
        self.assertIn('Not readable', Notification.objects.get(user=self.worker).message)

    def test_each_document_is_decided_alone(self):
        second = SkillDocument.objects.create(worker=self.worker, title='Plumber licence', document=pdf())
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {**TICKS, 'action': 'approve'})
        self.client.post(reverse('panel:skill_review', args=[second.pk]), {'action': 'reject', 'reason': 'Expired'})
        self.doc.refresh_from_db(); second.refresh_from_db()
        self.assertEqual((self.doc.status, second.status), ('approved', 'rejected'))
        self.assertTrue(User.objects.get(pk=self.worker.pk).is_verified)        # one approved is enough

    def test_approve_after_reject_clears_the_reason(self):
        self.client.force_login(self.rev)
        self.client.post(self.review_url, {'action': 'reject', 'reason': 'blurry'})
        self.client.post(self.review_url, {**TICKS, 'action': 'approve'})
        self.doc.refresh_from_db()
        self.assertEqual((self.doc.status, self.doc.reject_reason), ('approved', ''))

    def test_main_admin_can_review(self):
        self.client.force_login(self.boss)
        self.client.post(self.review_url, {**TICKS, 'action': 'approve'})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'approved')

    def test_staff_without_review_permission_cannot(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(self.review_url, {**TICKS, 'action': 'approve'}).status_code, 302)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_customer_and_anonymous_cannot(self):
        self.assertEqual(self.client.post(self.review_url, {**TICKS, 'action': 'approve'}).status_code, 302)
        self.client.force_login(self.customer)
        self.client.post(self.review_url, {**TICKS, 'action': 'approve'})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_review_url_is_post_only_and_unknown_action_does_nothing(self):
        self.client.force_login(self.rev)
        self.assertEqual(self.client.get(self.review_url).status_code, 405)
        self.client.post(self.review_url, {'action': 'delete-everything'})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.status, 'pending')

    def test_buttons_show_only_for_people_with_the_permission(self):
        self.client.force_login(self.rev)
        self.assertContains(self.client.get(self.detail_url), self.review_url)
        self.client.force_login(self.staff)
        page = self.client.get(self.detail_url)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, self.review_url)

    def test_reviewer_and_staff_can_open_the_file_from_the_panel(self):
        file_url = reverse('skill-file', args=[self.doc.pk])
        for user in (self.rev, self.staff, self.boss):
            self.client.force_login(user)
            self.assertContains(self.client.get(self.detail_url), file_url)
            self.assertEqual(self.client.get(file_url).status_code, 200, user.username)

    def test_subadmin_cannot_reach_the_document_of_a_superuser(self):
        mine = SkillDocument.objects.create(worker=self.boss, title='Boss paper', document=pdf())
        self.client.force_login(self.rev)
        self.assertEqual(self.client.get(reverse('panel:skill_detail', args=[mine.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('panel:skill_review', args=[mine.pk]), {**TICKS, 'action': 'approve'}).status_code, 404)

    def test_list_filter_and_search(self):
        other = User.objects.create_user('sumon_w', password='pw12345!', role='worker')
        SkillDocument.objects.create(worker=other, title='Welding licence', status='approved', document=pdf())
        self.client.force_login(self.rev)
        url = reverse('panel:skill_list')
        pending = self.client.get(url, {'status': 'pending'})
        self.assertContains(pending, 'Electrician certificate')
        self.assertNotContains(pending, 'Welding licence')
        self.assertContains(self.client.get(url, {'status': 'approved'}), 'Welding licence')
        self.assertContains(self.client.get(url, {'q': 'sumon'}), 'Welding licence')
        self.assertContains(self.client.get(url, {'status': 'nonsense'}), 'Electrician certificate')   # bad value ignored

    def test_dashboard_card_and_sidebar_link(self):
        self.client.force_login(self.rev)
        page = self.client.get(reverse('panel:dashboard'))
        self.assertContains(page, 'Skill documents to review')
        self.assertContains(page, reverse('panel:skill_list'))

    def test_user_page_lists_the_workers_documents(self):
        self.client.force_login(self.rev)
        page = self.client.get(reverse('panel:user_detail', args=[self.worker.pk]))
        self.assertContains(page, 'Electrician certificate')

    def test_only_the_reviewer_group_gets_the_review_permission(self):
        self.assertTrue(self.rev.has_perm('jobs.review_skilldocument'))
        self.assertFalse(self.staff.has_perm('jobs.review_skilldocument'))
        self.assertTrue(self.staff.has_perm('jobs.view_skilldocument'))


class BookingNotificationTests(PanelBase):
    """A booking status change in the panel tells the customer. The same status again tells nobody."""

    def test_status_change_notifies_once(self):
        from jobs.models import Application, Job
        worker = User.objects.create_user('w_n', password='pw12345!', role='worker')
        job = Job.objects.create(title='Fix tap', c_name='Self', description='d', location='Dhaka',
                                 salary=500, posted_by=worker)
        app = Application.objects.create(job=job, applicant=self.customer)
        self.client.force_login(self.boss)
        url = reverse('panel:booking_status', args=[app.pk])
        self.client.post(url, {'status': 'booked'})
        self.assertEqual(Notification.objects.filter(user=self.customer).count(), 1)
        self.assertIn('Booked', Notification.objects.get(user=self.customer).message)
        self.client.post(url, {'status': 'booked'})                  # same status again
        self.assertEqual(Notification.objects.filter(user=self.customer).count(), 1)
        