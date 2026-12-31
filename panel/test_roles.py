from django.urls import reverse

from jobs.models import Application, Category, Job, SkillDocument

from .tests import TICKS, PanelBase, User


class RoleTests(PanelBase):
    """What Staff and Skill Reviewer can and cannot do."""

    def setUp(self):
        self.worker = User.objects.create_user('work1', password='pw12345!', role='worker')
        self.kind = Category.objects.create(name='Roof T', slug='roof-t')

    def service(self, title, **more):
        job = Job.objects.create(title=title, description='d', location='Dhaka', salary=100,
                                 posted_by=self.worker, **more)
        job.categories.add(self.kind)
        return job

    def suspend(self, target):
        self.client.post(reverse('panel:user_status', args=[target.pk]), {'action': 'suspend'})
        target.refresh_from_db()
        return not target.is_active

    def test_staff_manages_workers_but_not_colleagues(self):
        self.client.force_login(self.staff)
        self.assertTrue(self.suspend(self.worker))
        self.assertFalse(self.suspend(self.rev))
        self.assertEqual(self.client.get(reverse('panel:user_edit', args=[self.rev.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('panel:user_edit', args=[self.staff.pk])).status_code, 200)
        page = self.client.get(reverse('panel:user_detail', args=[self.rev.pk]))
        self.assertNotContains(page, 'Suspend this user')
        listing = self.client.get(reverse('panel:user_list'))
        self.assertNotContains(listing, reverse('panel:user_edit', args=[self.rev.pk]))
        self.assertContains(listing, reverse('panel:user_edit', args=[self.worker.pk]))
        self.client.force_login(self.boss)                          # the main admin still can
        self.assertTrue(self.suspend(self.rev))

    def test_django_admin_follows_the_same_rule(self):
        self.client.force_login(self.staff)
        self.client.post('/admin/accounts/customuser/', {
            'action': 'suspend_users', '_selected_action': [self.rev.pk, self.worker.pk]})
        self.rev.refresh_from_db(); self.worker.refresh_from_db()
        self.assertEqual((self.rev.is_active, self.worker.is_active), (True, False))
        self.client.post(f'/admin/accounts/customuser/{self.rev.pk}/change/', {'email': 'x@x.com'})
        self.rev.refresh_from_db()
        self.assertTrue(self.rev.is_active and self.rev.email == '')

    def test_service_with_history_is_never_deleted(self):
        used, unused = self.service('Used'), self.service('Unused')
        Application.objects.create(job=used, applicant=self.customer, status='completed', price=100)
        for user in (self.staff, self.boss):
            self.client.force_login(user)
            self.client.post(reverse('panel:service_delete', args=[used.pk]))
            self.client.post(f'/admin/jobs/job/{used.pk}/delete/', {'post': 'yes'})
            self.client.post('/admin/jobs/job/', {'action': 'delete_selected', 'post': 'yes',
                                                  '_selected_action': [used.pk]})
            self.assertTrue(Job.objects.filter(pk=used.pk).exists())
        self.client.post(reverse('panel:service_delete', args=[unused.pk]))
        self.assertFalse(Job.objects.filter(pk=unused.pk).exists())

    def test_waiting_items_come_first_oldest_on_top(self):
        def doc(title, status):
            return SkillDocument.objects.create(worker=self.worker, title=title, category=self.kind,
                                                status=status, document='skill_documents/x.pdf')
        old, done, new = doc('a', 'pending'), doc('b', 'approved'), doc('c', 'pending')
        jobs = [self.service('a', review_status='pending'), self.service('b'),
                self.service('c', review_status='pending')]
        self.client.force_login(self.rev)
        page = self.client.get(reverse('panel:skill_list'))
        self.assertEqual(list(page.context['skills']), [old, new, done])
        page = self.client.get(reverse('panel:service_list'))
        self.assertEqual(list(page.context['services']), [jobs[0], jobs[2], jobs[1]])

    def test_only_the_reviewer_can_approve(self):
        job = self.service('Roof', review_status='pending')
        skill = SkillDocument.objects.create(worker=self.worker, title='Cert', category=self.kind,
                                             document='skill_documents/x.pdf')
        for user, result in ((self.staff, 'pending'), (self.rev, 'approved')):
            self.client.force_login(user)
            self.client.post(reverse('panel:skill_review', args=[skill.pk]), {**TICKS, 'action': 'approve'})
            self.client.post(reverse('panel:service_review', args=[job.pk]), {'action': 'approve'})
            skill.refresh_from_db(); job.refresh_from_db()
            self.assertEqual((skill.status, job.review_status), (result, result))
        for name in ('booking_list', 'payment_list', 'address_list'):       # still logged in as the reviewer
            self.assertEqual(self.client.get(reverse(f'panel:{name}')).status_code, 302)
